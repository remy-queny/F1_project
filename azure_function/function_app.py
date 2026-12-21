import json
import logging
import os
import tempfile

import azure.functions as func
import pandas as pd
import requests
from azure.storage.blob import BlobServiceClient

app = func.FunctionApp()

JOLPICA_BASE_URL = "https://api.jolpi.ca/ergast/f1/current"


def _get_blob_service_client() -> BlobServiceClient:
    """Initialise le client Azure Blob Storage à partir de la chaîne de connexion."""
    connection_string = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
    if not connection_string:
        raise ValueError(
            "La variable AZURE_STORAGE_CONNECTION_STRING "
            "est absente des variables d'environnement Azure."
        )
    return BlobServiceClient.from_connection_string(connection_string)


def _upload_dataframe_to_bronze(
    df: pd.DataFrame,
    blob_path: str,
    blob_service_client: BlobServiceClient,
) -> str:
    """Sauvegarde un DataFrame en Parquet et l'envoie dans le conteneur bronze."""
    filename = os.path.basename(blob_path)
    local_file_path = os.path.join(tempfile.gettempdir(), filename)

    df.to_parquet(local_file_path, index=False)
    logging.info("Fichier Parquet temporaire créé : %s", local_file_path)

    blob_client = blob_service_client.get_blob_client(
        container="bronze",
        blob=blob_path,
    )

    with open(local_file_path, "rb") as parquet_file:
        blob_client.upload_blob(parquet_file, overwrite=True)

    logging.info("Parquet Bronze envoyé avec succès : bronze/%s", blob_path)
    return f"bronze/{blob_path}"


def _ensure_columns(df: pd.DataFrame, expected_columns: list[str]) -> pd.DataFrame:
    """Garantit la présence et l'ordre des colonnes attendues dans le DataFrame."""
    if df.empty:
        return pd.DataFrame(columns=expected_columns)

    for column in expected_columns:
        if column not in df.columns:
            logging.warning("Colonne absente dans la réponse Jolpica : %s", column)
            df[column] = None

    return df[expected_columns]


def ingest_drivers(blob_service_client: BlobServiceClient) -> dict:
    """
    Récupère les pilotes de la saison actuelle depuis l'API Jolpica
    et charge le Parquet dans bronze/drivers/drivers_latest.parquet.
    """
    url = f"{JOLPICA_BASE_URL}/drivers.json?limit=100"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    data = response.json()

    drivers = data.get("MRData", {}).get("DriverTable", {}).get("Drivers", [])
    if not drivers:
        raise ValueError("L'API Jolpica n'a retourné aucun pilote.")

    expected_columns = [
        "driverId",
        "permanentNumber",
        "code",
        "url",
        "givenName",
        "familyName",
        "dateOfBirth",
        "nationality",
    ]
    df_drivers = _ensure_columns(pd.DataFrame(drivers), expected_columns)
    blob_uri = _upload_dataframe_to_bronze(
        df_drivers,
        "drivers/drivers_latest.parquet",
        blob_service_client,
    )

    return {
        "dataset": "drivers",
        "source": url,
        "blob": blob_uri,
        "row_count": len(df_drivers),
        "columns": df_drivers.columns.tolist(),
    }


def ingest_driver_standings(blob_service_client: BlobServiceClient) -> dict:
    """
    Récupère le classement des pilotes de la saison actuelle depuis l'API Jolpica
    et charge le Parquet dans bronze/standings/driver_standings_latest.parquet.
    """
    url = f"{JOLPICA_BASE_URL}/driverStandings.json?limit=100"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    data = response.json()

    standings_lists = (
        data.get("MRData", {})
        .get("StandingsTable", {})
        .get("StandingsLists", [])
    )

    rows = []
    if standings_lists:
        latest_list = standings_lists[0]
        season = latest_list.get("season")
        round_number = latest_list.get("round")

        for item in latest_list.get("DriverStandings", []):
            driver = item.get("Driver", {})
            constructors = item.get("Constructors", [])
            latest_constructor = constructors[-1] if constructors else {}
            all_constructors = " / ".join(
                c.get("name", "") for c in constructors if c.get("name")
            )

            rows.append(
                {
                    "season": season,
                    "round": round_number,
                    "position": item.get("position"),
                    "positionText": item.get("positionText"),
                    "points": item.get("points"),
                    "wins": item.get("wins"),
                    "driverId": driver.get("driverId"),
                    "permanentNumber": driver.get("permanentNumber"),
                    "code": driver.get("code"),
                    "givenName": driver.get("givenName"),
                    "familyName": driver.get("familyName"),
                    "dateOfBirth": driver.get("dateOfBirth"),
                    "nationality": driver.get("nationality"),
                    "constructorId": latest_constructor.get("constructorId"),
                    "constructorName": all_constructors
                    or latest_constructor.get("name"),
                    "constructorNationality": latest_constructor.get(
                        "nationality"
                    ),
                }
            )

    expected_columns = [
        "season",
        "round",
        "position",
        "positionText",
        "points",
        "wins",
        "driverId",
        "permanentNumber",
        "code",
        "givenName",
        "familyName",
        "dateOfBirth",
        "nationality",
        "constructorId",
        "constructorName",
        "constructorNationality",
    ]
    df_standings = _ensure_columns(pd.DataFrame(rows), expected_columns)
    blob_uri = _upload_dataframe_to_bronze(
        df_standings,
        "standings/driver_standings_latest.parquet",
        blob_service_client,
    )

    return {
        "dataset": "driver_standings",
        "source": url,
        "blob": blob_uri,
        "row_count": len(df_standings),
        "columns": df_standings.columns.tolist(),
    }


def ingest_constructor_standings(
    blob_service_client: BlobServiceClient,
) -> dict:
    """
    Récupère le classement des constructeurs de la saison actuelle depuis l'API Jolpica
    et charge le Parquet dans bronze/standings/constructor_standings_latest.parquet.
    """
    url = f"{JOLPICA_BASE_URL}/constructorStandings.json?limit=100"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    data = response.json()

    standings_lists = (
        data.get("MRData", {})
        .get("StandingsTable", {})
        .get("StandingsLists", [])
    )

    rows = []
    if standings_lists:
        latest_list = standings_lists[0]
        season = latest_list.get("season")
        round_number = latest_list.get("round")

        for item in latest_list.get("ConstructorStandings", []):
            constructor = item.get("Constructor", {})
            rows.append(
                {
                    "season": season,
                    "round": round_number,
                    "position": item.get("position"),
                    "positionText": item.get("positionText"),
                    "points": item.get("points"),
                    "wins": item.get("wins"),
                    "constructorId": constructor.get("constructorId"),
                    "constructorName": constructor.get("name"),
                    "constructorNationality": constructor.get("nationality"),
                    "url": constructor.get("url"),
                }
            )

    expected_columns = [
        "season",
        "round",
        "position",
        "positionText",
        "points",
        "wins",
        "constructorId",
        "constructorName",
        "constructorNationality",
        "url",
    ]
    df_constructors = _ensure_columns(pd.DataFrame(rows), expected_columns)
    blob_uri = _upload_dataframe_to_bronze(
        df_constructors,
        "standings/constructor_standings_latest.parquet",
        blob_service_client,
    )

    return {
        "dataset": "constructor_standings",
        "source": url,
        "blob": blob_uri,
        "row_count": len(df_constructors),
        "columns": df_constructors.columns.tolist(),
    }


def ingest_races(blob_service_client: BlobServiceClient) -> dict:
    """
    Récupère le calendrier des courses de la saison actuelle depuis l'API Jolpica
    et charge le Parquet dans bronze/races/races_latest.parquet.
    """
    url = f"{JOLPICA_BASE_URL}.json?limit=100"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    data = response.json()

    races = data.get("MRData", {}).get("RaceTable", {}).get("Races", [])

    rows = []
    for race in races:
        circuit = race.get("Circuit", {})
        location = circuit.get("Location", {})
        rows.append(
            {
                "season": race.get("season"),
                "round": race.get("round"),
                "raceName": race.get("raceName"),
                "date": race.get("date"),
                "time": race.get("time"),
                "circuitId": circuit.get("circuitId"),
                "circuitName": circuit.get("circuitName"),
                "locality": location.get("locality"),
                "country": location.get("country"),
                "lat": location.get("lat"),
                "long": location.get("long"),
                "url": race.get("url"),
            }
        )

    expected_columns = [
        "season",
        "round",
        "raceName",
        "date",
        "time",
        "circuitId",
        "circuitName",
        "locality",
        "country",
        "lat",
        "long",
        "url",
    ]
    df_races = _ensure_columns(pd.DataFrame(rows), expected_columns)
    blob_uri = _upload_dataframe_to_bronze(
        df_races,
        "races/races_latest.parquet",
        blob_service_client,
    )

    return {
        "dataset": "races",
        "source": url,
        "blob": blob_uri,
        "row_count": len(df_races),
        "columns": df_races.columns.tolist(),
    }


def ingest_race_results(blob_service_client: BlobServiceClient) -> dict:
    """
    Récupère l'ensemble des résultats de courses de la saison actuelle (avec pagination)
    et charge le Parquet dans bronze/results/race_results_latest.parquet.
    """
    limit = 100
    offset = 0
    total = None
    rows = []

    while total is None or offset < total:
        url = f"{JOLPICA_BASE_URL}/results.json?limit={limit}&offset={offset}"
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        data = response.json()

        mr_data = data.get("MRData", {})
        total = int(mr_data.get("total", 0))
        races = mr_data.get("RaceTable", {}).get("Races", [])

        if not races:
            break

        for race in races:
            circuit = race.get("Circuit", {})
            location = circuit.get("Location", {})
            for result in race.get("Results", []):
                driver = result.get("Driver", {})
                constructor = result.get("Constructor", {})
                race_time = result.get("Time", {})
                fastest_lap = result.get("FastestLap", {})
                fl_time = fastest_lap.get("Time", {})
                fl_speed = fastest_lap.get("AverageSpeed", {})

                rows.append(
                    {
                        "season": race.get("season"),
                        "round": race.get("round"),
                        "raceName": race.get("raceName"),
                        "raceDate": race.get("date"),
                        "circuitId": circuit.get("circuitId"),
                        "circuitName": circuit.get("circuitName"),
                        "country": location.get("country"),
                        "driverId": driver.get("driverId"),
                        "driverCode": driver.get("code"),
                        "givenName": driver.get("givenName"),
                        "familyName": driver.get("familyName"),
                        "driverNationality": driver.get("nationality"),
                        "constructorId": constructor.get("constructorId"),
                        "constructorName": constructor.get("name"),
                        "number": result.get("number"),
                        "grid": result.get("grid"),
                        "position": result.get("position"),
                        "positionText": result.get("positionText"),
                        "points": result.get("points"),
                        "laps": result.get("laps"),
                        "status": result.get("status"),
                        "raceTime": race_time.get("time"),
                        "fastestLapRank": fastest_lap.get("rank"),
                        "fastestLapNumber": fastest_lap.get("lap"),
                        "fastestLapTime": fl_time.get("time"),
                        "fastestLapSpeed": fl_speed.get("speed"),
                    }
                )

        offset += limit

    expected_columns = [
        "season",
        "round",
        "raceName",
        "raceDate",
        "circuitId",
        "circuitName",
        "country",
        "driverId",
        "driverCode",
        "givenName",
        "familyName",
        "driverNationality",
        "constructorId",
        "constructorName",
        "number",
        "grid",
        "position",
        "positionText",
        "points",
        "laps",
        "status",
        "raceTime",
        "fastestLapRank",
        "fastestLapNumber",
        "fastestLapTime",
        "fastestLapSpeed",
    ]
    df_results = _ensure_columns(pd.DataFrame(rows), expected_columns)
    blob_uri = _upload_dataframe_to_bronze(
        df_results,
        "results/race_results_latest.parquet",
        blob_service_client,
    )

    return {
        "dataset": "race_results",
        "source": f"{JOLPICA_BASE_URL}/results.json",
        "blob": blob_uri,
        "row_count": len(df_results),
        "columns": df_results.columns.tolist(),
    }


def ingest_all_f1_data() -> dict:
    """
    Exécute l'ingestion complète de toutes les tables F1 depuis l'API Jolpica
    vers la couche Bronze sur Azure Blob Storage.
    """
    logging.info("--- Début de l'ingestion complète F1 / Jolpica ---")
    blob_service_client = _get_blob_service_client()

    datasets = [
        ingest_drivers(blob_service_client),
        ingest_driver_standings(blob_service_client),
        ingest_constructor_standings(blob_service_client),
        ingest_races(blob_service_client),
        ingest_race_results(blob_service_client),
    ]

    logging.info("--- Fin de l'ingestion complète F1 / Jolpica ---")

    return {
        "status": "success",
        "message": "La couche Bronze complète a été actualisée avec Jolpica.",
        "datasets": datasets,
    }


@app.timer_trigger(
    schedule="0 0 2 * * *",
    arg_name="myTimer",
    run_on_startup=False,
    use_monitor=True,
)
def scheduled_ingestion(myTimer: func.TimerRequest) -> None:
    """
    Exécution automatique quotidienne.
    Met à jour l'ensemble des fichiers Parquet de la couche Bronze.
    """
    try:
        logging.info("--- Déclenchement planifié ---")
        ingest_all_f1_data()
    except Exception:
        logging.exception("Échec de l'ingestion F1 planifiée.")
        raise


@app.route(
    route="refresh-f1",
    methods=["POST"],
    auth_level=func.AuthLevel.FUNCTION,
)
def refresh_f1(req: func.HttpRequest) -> func.HttpResponse:
    """
    Exécution manuelle HTTP.

    Dans Azure Portal :
    refresh_f1 → Code + test → Test/exécution → POST → Exécuter.
    """
    try:
        logging.info("--- Déclenchement manuel HTTP ---")
        result = ingest_all_f1_data()

        return func.HttpResponse(
            body=json.dumps(result, ensure_ascii=False, indent=2),
            status_code=200,
            mimetype="application/json",
        )

    except Exception as error:
        logging.exception("Échec du rafraîchissement manuel F1.")
        response_body = {
            "status": "error",
            "message": str(error),
        }

        return func.HttpResponse(
            body=json.dumps(response_body, ensure_ascii=False, indent=2),
            status_code=500,
            mimetype="application/json",
        )
