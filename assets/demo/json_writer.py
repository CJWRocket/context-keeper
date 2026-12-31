import json


def render(rows):
    return json.dumps(rows, ensure_ascii=False)
