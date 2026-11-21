"""Check the synthetic seed with the URL validator from verified 0029 source."""

import ast
from dataclasses import dataclass
from pathlib import Path
import re
import sys
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def load_validator(path):
    names = {
        "CALENDAR_FEED_HOST", "CALENDAR_FEED_PATH", "_LOGIN_PATTERN", "_CHECK_PATTERN",
        "CalendarFeedError", "CalendarUrlInvalid", "CalendarUrlMismatch",
        "ValidatedFeedUrl", "_masked_login", "validate_feed_url",
    }
    tree = ast.parse(path.read_bytes(), filename=str(path))
    selected = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            name = node.targets[0].id if isinstance(node.targets[0], ast.Name) else None
        else:
            name = getattr(node, "name", None)
        if name in names:
            selected.append(node)
    namespace = dict(
        Account=SimpleNamespace, dataclass=dataclass, re=re,
        parse_qsl=parse_qsl, urlencode=urlencode, urlsplit=urlsplit, urlunsplit=urlunsplit,
    )
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), "exec"), namespace)
    return namespace["validate_feed_url"]


def check_seed(seed_path, validator_path):
    tree = ast.parse(seed_path.read_bytes(), filename=str(seed_path))
    [url_expression] = [
        node.value for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "url" for target in node.targets)
    ]
    if any(not isinstance(node, (ast.BinOp, ast.Add, ast.Mult, ast.Constant))
           for node in ast.walk(url_expression)):
        raise SystemExit("Expression inattendue pour l’URL de la fixture.")
    url = eval(compile(ast.Expression(url_expression), str(seed_path), "eval"), {"__builtins__": {}})
    validate_feed_url = load_validator(validator_path)
    try:
        result = validate_feed_url(url, SimpleNamespace(imt_username="queue@example.test"))
    except RuntimeError as error:
        raise SystemExit(getattr(error, "code", type(error).__name__)) from None
    if result.login != "queue@imta.fr" or result.normalized != url:
        raise SystemExit("Le login synthétique doit être canonique et encodé dans la fixture.")
    print("PASS: fixture calendrier acceptée par le validateur 0029 scellé")


if __name__ == "__main__":
    seed_path, validator_path = map(Path, sys.argv[1:])
    check_seed(seed_path, validator_path)
