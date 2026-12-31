"""INJUSDT Rolling VP. Select one independent lane by registry ID."""
import json
from pathlib import Path

from utils.model_registry import verify_model
from ..policy import RollingPolicy
from ..worker import create_worker

SYMBOL = "INJUSDT"


def create_model(submodel_id):
    package = verify_model(__file__)
    variant = package["variants"][submodel_id]
    if package["symbol"] != SYMBOL or variant["model_config"] not in package["model_files"]:
        raise ValueError("Invalid Rolling VP package binding")
    config = json.loads((Path(__file__).parent / variant["model_config"]).read_bytes())
    return RollingPolicy(config, package["fee_bps_per_side"])


def create_live_worker(submodel_id, database, venue, account):
    return create_worker(verify_model(__file__), submodel_id, create_model(submodel_id),
                         database, venue, account)
