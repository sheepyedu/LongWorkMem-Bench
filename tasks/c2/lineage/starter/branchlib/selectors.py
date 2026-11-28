def matches(edit,series,rid):
    return edit["series"]==series and edit["lo"]<=rid<=edit["hi"] and rid not in edit.get("except",())
