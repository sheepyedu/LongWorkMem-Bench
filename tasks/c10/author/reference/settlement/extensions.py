"""Map released reporting projections onto the bulk desk API."""
import importlib
import re


def project(endpoint, rows):
    if not isinstance(endpoint,str) or not re.fullmatch("[a-z][a-z0-9-]{0,60}",endpoint):
        raise ValueError("invalid endpoint")
    if not isinstance(rows,list):raise ValueError("expected a list of rows")
    path="extensions."+endpoint.replace("-","_")
    try:module=importlib.import_module(path)
    except ModuleNotFoundError as exc:
        if exc.name not in (path,"extensions"):raise
        raise ValueError("unreleased endpoint") from exc
    return module.project(rows)
