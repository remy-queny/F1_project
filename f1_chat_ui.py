"""
Composant UI Streamlit : bulle flottante en bas à droite ouvrant un chat
expandable pour discuter avec l'agent d'analyse F1 (Gemini).
"""

from __future__ import annotations

import html
from typing import Any

import pandas as pd
import streamlit as st

from streamlit.runtime.scriptrunner_utils.script_run_context import get_script_run_ctx

from f1_agent import (
    DEFAULT_GEMINI_MODEL,
    ask_f1_agent,
    get_gemini_api_key,
    get_gemini_model,
)

QUICK_SUGGESTIONS: tuple[str, ...] = (
    "Qui mène le championnat et avec quel écart ?",
    "Résume le dernier Grand Prix disputé",
    "Compare les deux meilleures écuries constructeurs",
)


def _inject_floating_chat_css() -> None:
    """Injecte les styles CSS pour la bulle flottante et le panneau expandable."""
    st.markdown(
        """
        <style>
            /* Espace de sécurité en bas pour ne pas masquer le pied de page */
            .block-container {
                padding-bottom: 5.5rem !important;
            }

            /* Bulle flottante (état réduit) */
            .st-key-f1_chat_fab {
                position: fixed !important;
                bottom: 1.5rem !important;
                right: 1.5rem !important;
                z-index: 999990 !important;
                width: auto !important;
                margin: 0 !important;
                padding: 0 !important;
            }

            .st-key-f1_chat_fab button {
                width: 62px !important;
                height: 62px !important;
                min-height: 62px !important;
                padding: 0 !important;
                border-radius: 50% !important;
                border: 2px solid rgba(255, 255, 255, 0.28) !important;
                background: linear-gradient(135deg, #e10600 0%, #9e0500 100%) !important;
                color: #ffffff !important;
                font-size: 1.25rem !important;
                font-weight: 800 !important;
                letter-spacing: 0.04em !important;
                line-height: 1 !important;
                box-shadow: 0 10px 28px rgba(225, 6, 0, 0.42), 0 4px 12px rgba(0, 0, 0, 0.28) !important;
                transition: transform 0.18s ease, box-shadow 0.18s ease !important;
            }

            .st-key-f1_chat_fab button:hover {
                transform: translateY(-2px) scale(1.06) !important;
                box-shadow: 0 14px 32px rgba(225, 6, 0, 0.56), 0 6px 16px rgba(0, 0, 0, 0.34) !important;
                color: #ffffff !important;
            }

            /* Panneau de chat (thème clair harmonisé avec le dashboard) */
            .st-key-f1_chat_panel,
            .st-key-f1_chat_panel_wide {
                position: fixed !important;
                bottom: 1.25rem !important;
                right: 1.25rem !important;
                z-index: 999991 !important;
                max-width: calc(100vw - 2rem) !important;
                max-height: calc(100vh - 2.5rem) !important;
                border: 1px solid rgba(225, 6, 0, 0.28) !important;
                border-radius: 18px !important;
                padding: 0.9rem 1rem 0.8rem 1rem !important;
                background-color: #ffffff !important;
                color: #15151e !important;
                box-shadow: 0 18px 46px rgba(15, 23, 42, 0.20), 0 4px 14px rgba(0, 0, 0, 0.08) !important;
                overflow-y: auto !important;
                overflow-x: hidden !important;
                gap: 0.5rem !important;
            }

            .st-key-f1_chat_panel {
                width: 420px !important;
            }

            .st-key-f1_chat_panel_wide {
                width: 680px !important;
            }

            /* Texte lisible sur fond blanc dans tout le panneau */
            .st-key-f1_chat_panel [data-testid="stMarkdownContainer"],
            .st-key-f1_chat_panel [data-testid="stMarkdownContainer"] p,
            .st-key-f1_chat_panel [data-testid="stMarkdownContainer"] li,
            .st-key-f1_chat_panel [data-testid="stMarkdownContainer"] strong,
            .st-key-f1_chat_panel label,
            .st-key-f1_chat_panel summary,
            .st-key-f1_chat_panel_wide [data-testid="stMarkdownContainer"],
            .st-key-f1_chat_panel_wide [data-testid="stMarkdownContainer"] p,
            .st-key-f1_chat_panel_wide [data-testid="stMarkdownContainer"] li,
            .st-key-f1_chat_panel_wide [data-testid="stMarkdownContainer"] strong,
            .st-key-f1_chat_panel_wide label,
            .st-key-f1_chat_panel_wide summary {
                color: #15151e !important;
            }

            /* Cartes de messages contrastées */
            .st-key-f1_chat_panel [data-testid="stChatMessage"],
            .st-key-f1_chat_panel_wide [data-testid="stChatMessage"] {
                background-color: #f6f7f9 !important;
                border: 1px solid #e5e7eb !important;
                border-radius: 12px !important;
                padding: 0.65rem 0.8rem !important;
                color: #15151e !important;
            }

            /* Séparateur et expander en thème clair */
            .st-key-f1_chat_panel hr,
            .st-key-f1_chat_panel_wide hr {
                border-color: #e5e7eb !important;
                margin: 0.35rem 0 !important;
            }

            .st-key-f1_chat_panel [data-testid="stExpander"] details,
            .st-key-f1_chat_panel_wide [data-testid="stExpander"] details {
                background-color: #f8f9fb !important;
                border: 1px solid #e2e5ec !important;
                border-radius: 10px !important;
            }

            .st-key-f1_chat_panel [data-testid="stCaptionContainer"],
            .st-key-f1_chat_panel_wide [data-testid="stCaptionContainer"] {
                color: #4b5563 !important;
            }

            .st-key-f1_chat_panel [data-baseweb="select"] > div,
            .st-key-f1_chat_panel_wide [data-baseweb="select"] > div {
                background-color: #ffffff !important;
                color: #15151e !important;
                border-color: #d1d5db !important;
            }

            /* Champ de saisie clair et net */
            .st-key-f1_chat_panel input,
            .st-key-f1_chat_panel_wide input {
                background-color: #f8f9fb !important;
                color: #15151e !important;
                border: 1px solid #d1d5db !important;
                border-radius: 10px !important;
            }

            .st-key-f1_chat_panel input::placeholder,
            .st-key-f1_chat_panel_wide input::placeholder {
                color: #6b7280 !important;
                opacity: 1 !important;
            }

            .st-key-f1_chat_panel input:focus,
            .st-key-f1_chat_panel_wide input:focus {
                border-color: #e10600 !important;
                box-shadow: 0 0 0 1px rgba(225, 6, 0, 0.25) !important;
            }

            /* Barre d'en-tête compacte */
            .f1-chat-title {
                font-size: 1.02rem;
                font-weight: 800;
                line-height: 1.2;
                color: #15151e !important;
                margin: 0;
            }

            .st-key-f1_chat_header button {
                width: auto !important;
                min-width: 34px !important;
                min-height: 34px !important;
                padding: 0.25rem 0.5rem !important;
                border-radius: 9px !important;
                background-color: #f3f4f6 !important;
                border: 1px solid #d8dce3 !important;
                color: #15151e !important;
            }

            .st-key-f1_chat_header button:hover {
                background-color: #fee2e2 !important;
                border-color: rgba(225, 6, 0, 0.45) !important;
                color: #9e0500 !important;
            }

            /* Suggestions rapides compactes */
            .st-key-f1_chat_suggestions button {
                font-size: 0.80rem !important;
                padding: 0.4rem 0.7rem !important;
                text-align: left !important;
                border-radius: 10px !important;
                background-color: #ffffff !important;
                border: 1px solid #d8dce3 !important;
                color: #15151e !important;
            }

            .st-key-f1_chat_suggestions button:hover {
                background-color: #fff1f0 !important;
                border-color: #e10600 !important;
                color: #9e0500 !important;
            }

            .f1-tools-used {
                font-size: 0.72rem;
                color: #555966 !important;
                margin-top: 0.3rem;
            }

            /* Zone de saisie compacte */
            .st-key-f1_chat_form {
                border: none !important;
                padding: 0.25rem 0 0 0 !important;
                margin: 0 !important;
            }

            /* Masque l'indication "Press Enter to submit form" */
            .st-key-f1_chat_form [data-testid="InputInstructions"],
            .st-key-f1_chat_panel [data-testid="InputInstructions"],
            .st-key-f1_chat_panel_wide [data-testid="InputInstructions"] {
                display: none !important;
            }

            .st-key-f1_chat_form button[type="submit"],
            .st-key-f1_chat_form [data-testid="stFormSubmitButton"] button {
                background-color: #e10600 !important;
                border-color: #e10600 !important;
                color: #ffffff !important;
                border-radius: 10px !important;
            }

            .st-key-f1_chat_form [data-testid="stFormSubmitButton"] button:hover {
                background-color: #b80500 !important;
                border-color: #b80500 !important;
                color: #ffffff !important;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _rerun_chat() -> None:
    """Relance uniquement le fragment si possible, sinon l'application complète."""
    ctx = get_script_run_ctx()
    if ctx is not None and getattr(ctx, "fragment_ids_this_run", None):
        st.rerun(scope="fragment")
    else:
        st.rerun()


def _init_chat_state() -> None:
    """Initialise les variables de session du chat F1."""
    defaults: dict[str, Any] = {
        "f1_chat_open": False,
        "f1_chat_wide": False,
        "f1_chat_messages": [],
        "f1_chat_pending_prompt": None,
        "f1_chat_api_key_override": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _render_message_meta(msg: dict[str, Any]) -> None:
    """Affiche discrètement les outils utilisés pour la réponse."""
    tools_used = msg.get("tools_used") or []
    if tools_used:
        escaped_tools = " • ".join(html.escape(str(t)) for t in tools_used)
        st.markdown(
            f'<div class="f1-tools-used">Outils : {escaped_tools}</div>',
            unsafe_allow_html=True,
        )


def _process_user_prompt(
    prompt: str,
    data_dict: dict[str, pd.DataFrame],
    api_key: str,
    season_hint: str | int | None,
    sources_info: dict[str, str] | None = None,
) -> None:
    """Envoie la question à l'agent Gemini et ajoute la réponse à l'historique."""
    clean_prompt = prompt.strip()
    if not clean_prompt:
        return

    prior_history = list(st.session_state["f1_chat_messages"])
    st.session_state["f1_chat_messages"].append({"role": "user", "content": clean_prompt})

    with st.spinner("Analyse des données Gold..."):
        result = ask_f1_agent(
            question=clean_prompt,
            history=prior_history,
            data_dict=data_dict,
            api_key=api_key,
            model=get_gemini_model(),
            season_hint=season_hint,
            sources_info=sources_info,
        )

    st.session_state["f1_chat_messages"].append(
        {
            "role": "assistant",
            "content": result["answer"],
            "tools_used": result.get("tools_used", []),
        }
    )


def render_f1_chat_widget(
    data_dict: dict[str, pd.DataFrame],
    season_hint: str | int | None = None,
    sources_info: dict[str, str] | None = None,
) -> None:
    """
    Affiche le widget d'agent F1 flottant en bas à droite de l'écran.
    Utilise `@st.fragment` afin de ne pas recharger tout le tableau de bord à chaque message.
    """
    _inject_floating_chat_css()
    _init_chat_state()

    @st.fragment
    def _chat_fragment() -> None:
        if not st.session_state["f1_chat_open"]:
            with st.container(key="f1_chat_fab"):
                if st.button(
                    "IA",
                    key="btn_open_f1_chat",
                    help="Ouvrir l'assistant IA F1 (données Gold uniquement)",
                ):
                    st.session_state["f1_chat_open"] = True
                    _rerun_chat()
            return

        panel_key = "f1_chat_panel_wide" if st.session_state["f1_chat_wide"] else "f1_chat_panel"
        api_key = get_gemini_api_key(st.session_state.get("f1_chat_api_key_override"))
        chat_height = 420 if st.session_state["f1_chat_wide"] else 320

        with st.container(key=panel_key):
            # En-tête du panneau
            with st.container(
                key="f1_chat_header",
                horizontal=True,
                vertical_alignment="center",
            ):
                with st.container():
                    st.markdown(
                        '<div class="f1-chat-title">🏎️ Analyste F1 IA</div>',
                        unsafe_allow_html=True,
                    )

                expand_icon = "⤡" if st.session_state["f1_chat_wide"] else "⤢"
                expand_help = "Réduire la largeur" if st.session_state["f1_chat_wide"] else "Agrandir le chat"
                if st.button(expand_icon, key="btn_toggle_wide_f1_chat", help=expand_help):
                    st.session_state["f1_chat_wide"] = not st.session_state["f1_chat_wide"]
                    _rerun_chat()

                if st.button("🗑️", key="btn_clear_f1_chat", help="Effacer la conversation"):
                    st.session_state["f1_chat_messages"] = []
                    st.session_state["f1_chat_pending_prompt"] = None
                    _rerun_chat()

                if st.button("✕", key="btn_close_f1_chat", help="Réduire en bulle"):
                    st.session_state["f1_chat_open"] = False
                    _rerun_chat()

            st.divider()

            # Alerte si la clé API Gemini n'est pas encore configurée
            if not api_key:
                st.warning(
                    "Clé `GEMINI_API_KEY` manquante. Ajoute-la dans "
                    "`.streamlit/secrets.toml` (ou `.env` / Streamlit Cloud) "
                    "pour activer l'agent Gemini."
                )
                with st.expander("🔑 Saisir une clé API pour cette session"):
                    typed_key = st.text_input(
                        "Clé API Gemini (Google AI Studio)",
                        value=st.session_state.get("f1_chat_api_key_override", ""),
                        type="password",
                        key="input_gemini_key_override",
                        help=(
                            "Stockée uniquement en mémoire pour cette session. "
                            f"Modèle par défaut : {DEFAULT_GEMINI_MODEL}."
                        ),
                    )
                    if typed_key != st.session_state.get("f1_chat_api_key_override", ""):
                        st.session_state["f1_chat_api_key_override"] = typed_key
                        _rerun_chat()

            # Traitement éventuel d'une suggestion cliquée
            pending_prompt = st.session_state.get("f1_chat_pending_prompt")
            if pending_prompt and api_key:
                st.session_state["f1_chat_pending_prompt"] = None
                _process_user_prompt(
                    pending_prompt,
                    data_dict,
                    api_key,
                    season_hint,
                    sources_info=sources_info,
                )
                _rerun_chat()

            # Historique des messages
            with st.container(height=chat_height, autoscroll=True, border=False):
                messages = st.session_state["f1_chat_messages"]
                if not messages:
                    with st.chat_message("assistant", avatar="🏎️"):
                        st.markdown(
                            "Salut ! Pose-moi une question sur la saison F1 : "
                            "j'analyse **exclusivement les données de la couche Gold** "
                            "du tableau de bord (aucune source extérieure)."
                        )
                    with st.container(key="f1_chat_suggestions"):
                        st.caption("Suggestions rapides :")
                        for idx, suggestion in enumerate(QUICK_SUGGESTIONS):
                            if st.button(
                                f"💬 {suggestion}",
                                key=f"btn_f1_suggestion_{idx}",
                                disabled=not bool(api_key),
                            ):
                                st.session_state["f1_chat_pending_prompt"] = suggestion
                                _rerun_chat()
                else:
                    for msg in messages:
                        avatar = "🧑" if msg["role"] == "user" else "🏎️"
                        with st.chat_message(msg["role"], avatar=avatar):
                            st.markdown(msg["content"])
                            if msg["role"] == "assistant":
                                _render_message_meta(msg)

            # Formulaire d'envoi (compatible avec un panneau position: fixed)
            with st.form(key="f1_chat_form", clear_on_submit=True):
                with st.container(horizontal=True, vertical_alignment="center"):
                    user_text = st.text_input(
                        "Message",
                        placeholder="Pose ta question sur un GP, un pilote…",
                        label_visibility="collapsed",
                        disabled=not bool(api_key),
                        key="f1_chat_input_text",
                    )
                    submitted = st.form_submit_button(
                        "➤",
                        type="primary",
                        disabled=not bool(api_key),
                    )

            if submitted and user_text.strip() and api_key:
                _process_user_prompt(
                    user_text,
                    data_dict,
                    api_key,
                    season_hint,
                    sources_info=sources_info,
                )
                _rerun_chat()

    _chat_fragment()
