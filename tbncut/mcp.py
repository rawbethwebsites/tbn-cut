"""TBN Cut's connection for Claude: the editor's own buttons as tools, over the Model Context Protocol (stdin/stdout).

    python -m tbncut.mcp

It only talks to the running app on this Mac, so every change shows up live in the window and Undo works on it.
There is no tool that saves a video: ask_to_save puts a question on the user's screen, and only their click saves."""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('TBNCUT_PORT', '4321')}/api/"
WAIT = 300
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = """TBN Cut is the user's own video editor. These tools press its buttons, and the user watches each change happen.
Start with get_edit: shot and line numbers move after longer, remove and swap, so use the numbers from the newest answer.
A teaser's length and song never change. Two rules always hold: never family in a video, never anyone smoking.
Saving is the user's decision: ask_to_save shows them a box, and only their click saves. Never press it for them."""

TEASER = {"teaser": {"type": "string", "description": "The teaser's name, as list_teasers gives it"}}
SHOT = {"shot": {"type": "integer", "minimum": 1, "description": "Shot number from the newest get_edit answer"}}


def _tool(name: str, about: str, more: dict | None = None, needs: tuple = (), teaser: bool = True) -> dict:
    props = {**(TEASER if teaser else {}), **(more or {})}
    return {"name": name, "description": about, "inputSchema": {
        "type": "object", "properties": props, "required": [*(["teaser"] if teaser else []), *needs], "additionalProperties": False}}


TOOLS = [
    _tool("list_teasers", "Teasers that can be edited, newest first, and which one the user has open now.", teaser=False),
    _tool("get_edit", "Every shot (number, time, what it shows, transition), every line of words, the look, and whether a save is waiting."),
    _tool("swap_shot", "Try a different shot in this place. TBN Cut picks it from the user's clips; call again for another. Takes about 30 seconds.", SHOT, ("shot",)),
    _tool("make_shot_longer", "Stay on this shot one more beat. A neighbour gets shorter.", SHOT, ("shot",)),
    _tool("remove_shot", "Take a shot out. The shot beside it fills the gap.", SHOT, ("shot",)),
    _tool("set_transition", "How the video moves INTO this shot. Not for shot 1. Best on the big hits only.",
          {**SHOT, "transition": {"type": "string", "enum": ["none", "whip", "zoom", "leak", "glitch"]}}, ("shot", "transition")),
    _tool("set_look", "The colours of the whole video.",
          {"look": {"type": "string", "enum": ["as filmed", "matched", "warm", "cool", "punchy", "mono"]}}, ("look",)),
    _tool("change_words", "Change one line of the words on screen. Empty text takes the line out.",
          {"line": {"type": "integer", "minimum": 1}, "text": {"type": "string", "maxLength": 300}}, ("line", "text")),
    _tool("add_words", "Add new words on screen at a quiet moment.",
          {"at": {"type": "number", "minimum": 0, "description": "Seconds from the start"}, "text": {"type": "string", "maxLength": 300}}, ("at", "text")),
    _tool("undo", "Go back one change."),
    _tool("ask_to_save", "Ask the user whether to save the finished video at full quality. Only call it when the user wants it saved."),
]
ACTIONS = {"swap_shot": "swap", "make_shot_longer": "longer", "remove_shot": "remove", "set_transition": "transition",
           "set_look": "look", "change_words": "line", "add_words": "add", "undo": "undo"}


class Problem(Exception):
    """Something to tell Claude in plain words."""


def _http(path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data, {"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=WAIT) as r:
            reply = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            reply = json.load(e)
        except ValueError:
            raise Problem(f"TBN Cut answered with an error ({e.code}).") from None
    except (urllib.error.URLError, TimeoutError):
        raise Problem("TBN Cut isn't open, or took too long. Open the TBN Cut app and try again.") from None
    if not reply.get("ok"):
        raise Problem(reply.get("error") or "That didn't work.")
    return reply


def find(name: str, http=_http) -> str:
    """The teaser's folder from its name."""
    known = http("studio/teasers")["teasers"]
    hit = [t["work"] for t in known if t["name"].lower() == str(name).strip().lower()]
    if not hit:
        raise Problem("There's no teaser with that name. These exist: " + "; ".join(t["name"] for t in known))
    return hit[0]


def describe(p: dict) -> dict:
    """The edit in few words, with the numbers people see: from 1."""
    lines = [{"line": k + 1, "at": round(p["words"][a]["s"], 1), "text": " ".join(w["w"] for w in p["words"][a:z])}
             for k, (a, z) in enumerate(p["lines"])]
    shots = [{"shot": k + 1, "at": round(s["start"], 1), "seconds": round(s["seconds"], 1), "shows": s["about"],
              **({"transition": s["into"]} if s.get("into") else {})} for k, s in enumerate(p["shots"])]
    warn = {"warning": "The newest shot couldn't be checked for smoking. Tell the user to look at it before saving."} if p.get("unchecked") else {}
    return {"seconds": p["seconds"], "look": p.get("look") or "as filmed", "changes_to_undo": p["undo"], **warn, "shots": shots, "words": lines}


def _number(args: dict, key: str) -> int:
    n = args.get(key)
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise Problem(f"Give the {key} number, counting from 1.")
    return n - 1


def call(name: str, args: dict, http=_http) -> dict:
    if name == "list_teasers":
        known, now = http("studio/teasers")["teasers"], http("chat").get("open", "")
        return {"open_now": now, "teasers": [{"name": t["name"], "edited": t["edited"]} for t in known]}
    work = find(args.get("teaser", ""), http)
    if name == "ask_to_save":
        http("save/ask", {"work": work})
        return {"asked": True, "note": "A box is on the user's screen now. Nothing is saved until they press Save there."}
    if name == "get_edit":
        reply = describe(http("studio/open?work=" + urllib.parse.quote(work)))
        ask = http("chat").get("ask") or {}
        return {**reply, **({"save": ask["state"]} if ask.get("work") == work else {})}
    body = {"work": work, "action": ACTIONS[name]}
    if name in ("swap_shot", "make_shot_longer", "remove_shot", "set_transition"):
        body["shot"] = _number(args, "shot")
    if name == "set_transition":
        body["text"] = "" if args.get("transition") == "none" else str(args.get("transition"))
    elif name == "set_look":
        body["text"] = "" if args.get("look") == "as filmed" else str(args.get("look"))
    elif name == "change_words":
        body |= {"shot": _number(args, "line"), "text": str(args.get("text", ""))}
    elif name == "add_words":
        body |= {"at": args.get("at"), "text": str(args.get("text", ""))}
    return {"done": True, "edit_now": describe(http("studio/change", body))}


def answer(line: str, run=call) -> str | None:
    """One JSON message in, at most one out."""
    def out(**more) -> str:
        return json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), **more}, ensure_ascii=False)
    msg: dict = {}
    try:
        got = json.loads(line)
        if not isinstance(got, dict):
            raise ValueError
        msg = got
    except ValueError:
        return out(error={"code": -32700, "message": "Not valid JSON"})
    if "id" not in msg or "method" not in msg:
        return None
    params, method = msg.get("params") or {}, msg["method"]
    if method == "initialize":
        asked = params.get("protocolVersion")
        return out(result={"protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                           "serverInfo": {"name": "tbn-cut", "version": "1.0.0"}, "instructions": INSTRUCTIONS})
    if method == "ping":
        return out(result={})
    if method == "tools/list":
        return out(result={"tools": TOOLS})
    if method != "tools/call":
        return out(error={"code": -32601, "message": f"Unknown method {method}"})
    if params.get("name") not in {t["name"] for t in TOOLS}:
        return out(error={"code": -32602, "message": "Unknown tool"})
    try:
        text, bad = json.dumps(run(params["name"], params.get("arguments") or {}), ensure_ascii=False), False
    except Problem as e:
        text, bad = str(e), True
    except (KeyError, TypeError, ValueError) as e:
        print(f"tbn-cut {params['name']}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        text, bad = "TBN Cut gave an answer I couldn't read.", True
    return out(result={"content": [{"type": "text", "text": text}], "isError": bad})


def main() -> None:
    for line in sys.stdin:
        if line.strip() and (reply := answer(line)):
            print(reply, flush=True)


if __name__ == "__main__":
    main()
