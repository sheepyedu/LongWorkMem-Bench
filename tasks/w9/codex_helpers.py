from .office import TOOLS


def specs():
    return [{**tool, "name": "office_" + tool["name"]} for tool in TOOLS]


def allowed():
    return [tool["name"] for tool in specs()]
