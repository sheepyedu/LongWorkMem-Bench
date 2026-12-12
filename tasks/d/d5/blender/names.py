"""Bone names are case insensitive, with dot or underscore side suffixes."""


def canon(name):
    return name.lower().replace(".", "_")
