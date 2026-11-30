"""Local human reader for the same versioned actions as the model seat."""

import base64
import io
import json

from PIL import Image


def play(session):
    while True:
        view = session.request({})
        print(
            f"\n{view.get('title', 'Case closed')}  |  {view['location']}  {view['focus']}"
        )
        print(view.get("assignment", ""))
        if "score" in view:
            print(f"Final score: {view['score']}")
        if "question" in view:
            print(view["question"], " / ".join(view.get("options", ())))
        choices = list(view["actions"])
        for index, key in enumerate(choices, 1):
            print(f"{index:2}. {view['actions'][key]}")
        try:
            choice = input("Choice (q to save and quit): ").strip()
            if choice.lower() == "q":
                return
            index = int(choice) - 1
            if not 0 <= index < len(choices):
                raise ValueError("Choose a listed number")
            action = choices[index]
            args = {"action": action, "version": view["version"]}
            if action == "read":
                for r in view["records"]:
                    print(r["id"], r["title"])
                args["id"] = input("Record id: ")
            elif action == "file":
                args["answer"] = input("Answer: ")
            elif action == "notes":
                print(session.request({"action": "notes"})["notes"])
                text = input("Replacement note (Enter to keep): ")
                if text:
                    args["text"] = text
            elif action in ("consult", "archive", "local", "reenact"):
                if action != "local":
                    number = input("Conversation ID (Enter for catalogue): ").strip()
                    if number:
                        args["conversation"] = int(number)
                    if action != "reenact":
                        args["search"] = input("Search (Enter for all): ").strip()
                if action != "reenact":
                    args["page"] = int(input("Page (starts at 0): ") or "0")
            result = session.request(args)
            if result.get("type") == "image":
                with Image.open(io.BytesIO(base64.b64decode(result["data"]))) as image:
                    image.show()
            for key in (
                "lines",
                "catalogue",
                "entries",
                "local_scenes",
                "observation",
                "description",
            ):
                if key in result:
                    print(json.dumps(result[key], ensure_ascii=False, indent=2))
        except EOFError:
            return
        except ValueError as exc:
            print(exc)
