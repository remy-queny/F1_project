"""
Agent d'analyse Formule 1 propulsé par l'API Gemini (google-genai).

Architecture :
- Données structurées exclusivement (Couche Gold du dashboard) :
  Interrogation exacte en lecture seule via DuckDB SQL sur les 5 tables chargées
  dans Streamlit (`driver_standings`, `constructor_standings`, `season_races`,
  `race_results_detail`, `drivers_by_country`).
- Aucune source externe (pas de recherche web, pas d'articles tiers).
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

# =============================================================================
# CONSTANTES
# =============================================================================

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

AVAILABLE_GEMINI_MODELS: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-helium",
)

TABLE_DESCRIPTIONS: dict[str, str] = {
    "driver_standings": (
        "Classement actuel du championnat pilotes (position, points, écart au leader, "
        "victoires, podiums, pole positions, meilleurs tours, courses disputées, position moyenne)."
    ),
    "constructor_standings": (
        "Classement actuel du championnat constructeurs (position, points, part des points %, "
        "écart au leader, victoires, podiums, pole positions, meilleurs tours, meilleure position)."
    ),
    "season_races": (
        "Calendrier et synthèse des Grands Prix de la saison (manche, date, heure UTC, circuit, "
        "ville, pays, statut 'Terminée'/'À venir', podium, pole position, meilleur tour)."
    ),
    "race_results_detail": (
        "Résultats détaillés pilote par pilote pour chaque Grand Prix disputé "
        "(grille, arrivée, gain de positions, tours, temps, statut, meilleur tour, vitesse, points)."
    ),
    "drivers_by_country": (
        "Répartition des pilotes de la saison par nationalité (nationalite, nombre_de_pilotes)."
    ),
}

MAX_SQL_ROWS = 100
MAX_AGENT_ITERATIONS = 6
MAX_HISTORY_MESSAGES = 12

_FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b("
    r"INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|MERGE|"
    r"ATTACH|DETACH|COPY|EXPORT|IMPORT|PRAGMA|INSTALL|LOAD|SET|RESET|"
    r"CALL|CHECKPOINT|VACUUM|USE|GRANT|REVOKE|"
    r"READ_CSV|READ_CSV_AUTO|READ_PARQUET|READ_JSON|READ_JSON_AUTO|"
    r"READ_JSON_OBJECTS|READ_BLOB|GLOB|SNIFF_CSV|ST_READ"
    r")\b",
    re.IGNORECASE,
)


# =============================================================================
# LECTURE DE LA CONFIGURATION / CLÉ API
# =============================================================================


def _read_dotenv_value(key: str) -> str | None:
    """Lit une clé simple depuis .env à la racine du projet si présente."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return None
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip().strip('"').strip("'") or None
    except OSError:
        return None
    return None


def get_config_value(key: str, default: str | None = None) -> str | None:
    """Récupère une valeur depuis st.secrets, l'environnement ou .env."""
    try:
        import streamlit as st

        if key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val:
                return val
    except Exception:
        pass

    env_val = os.environ.get(key)
    if env_val and env_val.strip():
        return env_val.strip()

    dotenv_val = _read_dotenv_value(key)
    if dotenv_val:
        return dotenv_val

    return default


def get_gemini_api_key(session_override: str | None = None) -> str | None:
    """Retourne la clé API Gemini (session, secrets Streamlit, env ou .env)."""
    if session_override and session_override.strip():
        return session_override.strip()
    return get_config_value("GEMINI_API_KEY")


def get_gemini_model() -> str:
    """Retourne l'identifiant de modèle Gemini configuré."""
    return get_config_value("GEMINI_MODEL", DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL


# =============================================================================
# DUCKDB EN MÉMOIRE (LECTURE SEULE SUR LES 5 TABLES GOLD DU DASHBOARD)
# =============================================================================


def _strip_sql_comments(sql: str) -> str:
    """Supprime les commentaires SQL -- et /* */ avant validation."""
    cleaned = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    cleaned = re.sub(r"--[^\n]*", " ", cleaned)
    return cleaned.strip()


def validate_readonly_sql(sql: str) -> str:
    """
    Valide qu'une requête SQL est une unique instruction SELECT/WITH en lecture seule.
    Lève ValueError si la requête est dangereuse ou invalide.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("La requête SQL est vide.")

    without_comments = _strip_sql_comments(sql)
    normalized = without_comments.rstrip()
    if normalized.endswith(";"):
        normalized = normalized[:-1].rstrip()

    if not normalized:
        raise ValueError("La requête SQL ne contient aucune instruction exécutable.")

    if ";" in normalized:
        raise ValueError("Une seule instruction SQL SELECT/WITH est autorisée à la fois.")

    first_token = normalized.split(None, 1)[0].upper()
    if first_token not in ("SELECT", "WITH"):
        raise ValueError("Seules les requêtes SQL en lecture seule (SELECT ou WITH) sont autorisées.")

    match = _FORBIDDEN_SQL_PATTERN.search(normalized)
    if match:
        raise ValueError(f"Mot-clé SQL interdit en lecture seule : {match.group(1).upper()}.")

    return normalized


def _json_safe(value: Any) -> Any:
    """Convertit les valeurs pandas/numpy/dates en types JSON natifs."""
    if value is None:
        return None
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        fval = float(value)
        return None if (np.isnan(fval) or np.isinf(fval)) else fval
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float) and (np.isnan(value) or np.isinf(value)):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def _build_duckdb_connection(data_dict: dict[str, pd.DataFrame]) -> duckdb.DuckDBPyConnection:
    """Crée une connexion DuckDB isolée en mémoire avec les 5 tables enregistrées."""
    con = duckdb.connect(":memory:")
    for table_name, df in data_dict.items():
        if isinstance(df, pd.DataFrame):
            con.register(table_name, df)
    # Empêche tout accès disque, réseau ou extension externe
    con.execute("SET enable_external_access = false")
    return con


def build_schema_summary(data_dict: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Construit un résumé compact des tables et colonnes disponibles."""
    tables: dict[str, Any] = {}
    for name, df in data_dict.items():
        if not isinstance(df, pd.DataFrame):
            continue
        tables[name] = {
            "description": TABLE_DESCRIPTIONS.get(name, "Table Gold chargée dans le dashboard."),
            "row_count": int(len(df)),
            "columns": [
                {"name": str(col), "dtype": str(dtype)}
                for col, dtype in df.dtypes.items()
            ],
        }
    return {"tables": tables}


def execute_sql_on_data(data_dict: dict[str, pd.DataFrame], sql: str) -> dict[str, Any]:
    """Exécute une requête SQL validée en lecture seule sur les tables Gold du dashboard."""
    try:
        safe_sql = validate_readonly_sql(sql)
    except ValueError as err:
        return {"error": str(err)}

    con = _build_duckdb_connection(data_dict)
    try:
        cursor = con.execute(safe_sql)
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        raw_rows = cursor.fetchmany(MAX_SQL_ROWS + 1)
        truncated = len(raw_rows) > MAX_SQL_ROWS
        rows_to_return = raw_rows[:MAX_SQL_ROWS]
        records = [
            {col: _json_safe(val) for col, val in zip(columns, row)}
            for row in rows_to_return
        ]
        return {
            "columns": columns,
            "row_count": len(records),
            "truncated": truncated,
            "rows": records,
        }
    except Exception as err:
        return {"error": f"Erreur SQL DuckDB : {err}"}
    finally:
        con.close()


# =============================================================================
# GESTION DES ERREURS & BASCULE DE MODÈLES
# =============================================================================


def _is_retryable_or_unavailable(err: Exception) -> bool:
    """Détecte une erreur transitoire de surcharge (503/504) ou d'indisponibilité modèle."""
    code = getattr(err, "code", None)
    if code in (503, 504):
        return True
    lower = str(err).lower()
    return any(
        token in lower
        for token in (
            "503",
            "504",
            "unavailable",
            "high demand",
            "overloaded",
            "temporarily unavailable",
            "try again later",
        )
    )


def _is_model_not_found(err: Exception) -> bool:
    """Détecte si l'identifiant de modèle est introuvable/indisponible sur la clé API."""
    code = getattr(err, "code", None)
    if code == 404:
        return True
    lower = str(err).lower()
    return "not_found" in lower or "404" in lower


def _model_candidates(primary_model: str) -> list[str]:
    """Construit la liste ordonnée des modèles à essayer (principal puis fallbacks)."""
    ordered: list[str] = []
    for candidate in (primary_model, *AVAILABLE_GEMINI_MODELS):
        clean = (candidate or "").strip()
        if clean and clean not in ordered:
            ordered.append(clean)
    return ordered


def _friendly_gemini_error(err: Exception) -> str:
    """Traduit les erreurs API Gemini en messages clairs en français."""
    raw = str(err)
    lower = raw.lower()
    if "api_key_invalid" in lower or "api key not valid" in lower or "401" in lower:
        return (
            "Clé API Gemini invalide. Vérifie `GEMINI_API_KEY` dans "
            "`.streamlit/secrets.toml` (ou saisis une clé valide dans le panneau de configuration)."
        )
    if "429" in lower or "quota" in lower or "resource_exhausted" in lower:
        return (
            "Quota API Gemini atteint (erreur 429). Patiente un instant ou vérifie ton quota "
            "sur Google AI Studio."
        )
    if "not_found" in lower or "404" in lower:
        return (
            f"Modèle Gemini introuvable ({raw}). Tu peux définir `GEMINI_MODEL` "
            f"(par défaut `{DEFAULT_GEMINI_MODEL}`) dans `.streamlit/secrets.toml`."
        )
    if _is_retryable_or_unavailable(err):
        return (
            "Les modèles Gemini configurés sont temporairement surchargés (erreur 503). "
            "Réessaie dans quelques instants ou sélectionne un autre modèle dans les paramètres du chat."
        )
    return f"Erreur lors de l'appel à Gemini : {raw}"


# =============================================================================
# BOUCLE PRINCIPALE DE L'AGENT (DONNÉES GOLD UNIQUEMENT)
# =============================================================================


def _build_system_instruction(
    data_dict: dict[str, pd.DataFrame],
    season_hint: str | int | None = None,
    sources_info: dict[str, str] | None = None,
) -> str:
    """Construit l'instruction système en intégrant le schéma exact des tables Gold."""
    schema_json = json.dumps(build_schema_summary(data_dict), ensure_ascii=False, indent=2)
    season_text = f"Saison affichée dans le dashboard : {season_hint}." if season_hint else ""
    sources_text = ""
    if sources_info:
        sources_lines = "\n".join(f"- {k} : {v}" for k, v in sources_info.items())
        sources_text = f"\nORIGINE DES TABLES CHARGÉES :\n{sources_lines}\n"
    return (
        "Tu es l'assistant analyste Formule 1 intégré au tableau de bord Streamlit du projet.\n"
        f"{season_text}\n"
        f"{sources_text}\n"
        "TA SOURCE UNIQUE :\n"
        "Tu dois t'appuyer **EXCLUSIVEMENT** sur les **5 tables de la couche Gold** chargées "
        "dans le dashboard, accessibles en lecture seule via `query_f1_database(sql)` (DuckDB SQL).\n\n"
        "RÈGLES STRICTES :\n"
        "- Réponds toujours en français, de manière claire, précise et concise (adaptée à une fenêtre de chat).\n"
        "- Utilise systématiquement `query_f1_database(sql)` pour répondre avec des chiffres exacts "
        "(classements, points, écarts, résultats de course, poles, meilleurs tours, calendrier, nationalités).\n"
        "- N'utilise et ne cite **AUCUNE** source extérieure (ni Formula 1, ni Canal+, ni presse, ni web, ni connaissances hors tables Gold).\n"
        "- Ne fabrique jamais de statistiques ni de faits de contexte absents des tables Gold.\n"
        "- Si une question demande des informations qui ne figurent pas dans les tables Gold "
        "(par exemple des interviews, incidents non présents, rumeurs, actualités externes ou saisons absentes), "
        "indique clairement que tu n'as accès qu'aux données de la couche Gold.\n"
        "- Attention à la casse dans les tables SQL : `nom_pilote` est en majuscules, `nom_complet` "
        "est au format « Prénom NOM ». Utilise `ILIKE` pour les filtres texte.\n"
        "- Pour le calendrier, `statut_course` vaut `'Terminée'` ou `'À venir'`.\n\n"
        "SCHÉMA EXACT DES 5 TABLES GOLD (DUCKDB) :\n"
        f"{schema_json}"
    )


def _build_conversation_contents(
    history: list[dict[str, Any]],
    question: str,
) -> list[types.Content]:
    """Convertit l'historique Streamlit récent en objets `types.Content` Gemini."""
    contents: list[types.Content] = []
    for msg in history[-MAX_HISTORY_MESSAGES:]:
        role = msg.get("role")
        text = str(msg.get("content", "")).strip()
        if not text:
            continue
        gemini_role = "user" if role == "user" else "model"
        contents.append(
            types.Content(role=gemini_role, parts=[types.Part.from_text(text=text)])
        )
    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=question.strip())])
    )
    return contents


def ask_f1_agent(
    question: str,
    history: list[dict[str, Any]],
    data_dict: dict[str, pd.DataFrame],
    api_key: str,
    model: str | None = None,
    season_hint: str | int | None = None,
    sources_info: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    Exécute un tour de conversation avec l'agent F1 Gemini (données Gold uniquement).

    Retourne un dictionnaire :
    - `answer`: texte markdown de la réponse
    - `tools_used`: libellés des outils utilisés pendant la réponse
    - `model_used`: identifiant du modèle ayant réellement répondu
    - `error`: True si une erreur bloquante est survenue
    """
    clean_question = (question or "").strip()
    if not clean_question:
        return {
            "answer": "Pose-moi une question sur les données Gold de la saison F1.",
            "tools_used": [],
            "model_used": None,
            "error": False,
        }

    primary_model = (model or get_gemini_model()).strip()
    client = genai.Client(api_key=api_key)
    candidates = _model_candidates(primary_model)

    system_instruction = _build_system_instruction(
        data_dict,
        season_hint=season_hint,
        sources_info=sources_info,
    )

    last_err: Exception | None = None

    for candidate_idx, candidate_model in enumerate(candidates):
        tools_used: list[str] = []

        def _record_tool(label: str) -> None:
            if label not in tools_used:
                tools_used.append(label)

        def get_database_schema() -> dict[str, Any]:
            """Retourne les 5 tables Gold, descriptions, nombres de lignes et colonnes disponibles."""
            _record_tool("Schéma Gold")
            return build_schema_summary(data_dict)

        def query_f1_database(sql: str) -> dict[str, Any]:
            """Exécute une requête SQL DuckDB en lecture seule (SELECT/WITH) sur les 5 tables Gold.

            Args:
                sql: Requête SQL DuckDB SELECT ou WITH valide.
            """
            _record_tool("Données Gold (SQL)")
            return execute_sql_on_data(data_dict, sql)

        tool_map = {
            "get_database_schema": get_database_schema,
            "query_f1_database": query_f1_database,
        }

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[get_database_schema, query_f1_database],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

        contents = _build_conversation_contents(history, clean_question)

        # Sur le modèle principal, effectue 1 nouvel essai rapide après 503 avant de basculer
        max_attempts = 2 if candidate_idx == 0 else 1
        should_fallback = False

        for attempt in range(max_attempts):
            try:
                for _ in range(MAX_AGENT_ITERATIONS):
                    response = client.models.generate_content(
                        model=candidate_model,
                        contents=contents,
                        config=config,
                    )

                    function_calls = response.function_calls or []
                    if not function_calls:
                        answer_text = (response.text or "").strip()
                        if not answer_text:
                            answer_text = (
                                "Je n'ai pas pu formuler de réponse pour cette question. "
                                "Essaie de la reformuler."
                            )
                        return {
                            "answer": answer_text,
                            "tools_used": tools_used,
                            "model_used": candidate_model,
                            "error": False,
                        }

                    # Ajoute le tour du modèle tel quel (préserve les thought_signatures Gemini 3.x)
                    if response.candidates and response.candidates[0].content:
                        contents.append(response.candidates[0].content)

                    response_parts: list[types.Part] = []
                    for call in function_calls:
                        fn_name = call.name
                        fn_args = dict(call.args or {})
                        fn = tool_map.get(fn_name)
                        if fn is None:
                            tool_output: dict[str, Any] = {"error": f"Outil inconnu : {fn_name}"}
                        else:
                            try:
                                tool_output = fn(**fn_args)
                            except TypeError as err:
                                tool_output = {"error": f"Arguments invalides pour {fn_name} : {err}"}
                            except Exception as err:
                                tool_output = {"error": f"Erreur dans {fn_name} : {err}"}

                        response_parts.append(
                            types.Part.from_function_response(
                                name=fn_name,
                                response=tool_output,
                            )
                        )

                    contents.append(types.Content(role="user", parts=response_parts))

                return {
                    "answer": (
                        "J'ai effectué trop d'étapes d'analyse pour cette question. "
                        "Peux-tu préciser ta demande (par exemple le Grand Prix ou le pilote visé) ?"
                    ),
                    "tools_used": tools_used,
                    "model_used": candidate_model,
                    "error": False,
                }

            except (genai_errors.APIError, Exception) as err:
                last_err = err
                if _is_retryable_or_unavailable(err):
                    if attempt + 1 < max_attempts:
                        time.sleep(0.5)
                        contents = _build_conversation_contents(history, clean_question)
                        tools_used.clear()
                        continue
                    should_fallback = True
                    break
                if _is_model_not_found(err):
                    should_fallback = True
                    break
                return {
                    "answer": _friendly_gemini_error(err),
                    "tools_used": tools_used,
                    "model_used": candidate_model,
                    "error": True,
                }

        if not should_fallback:
            break

    return {
        "answer": _friendly_gemini_error(last_err or RuntimeError("Aucun modèle Gemini disponible.")),
        "tools_used": [],
        "model_used": None,
        "error": True,
    }
