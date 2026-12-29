"""Contract v0.13 (D-042) forms in the frozen-contract asm checks (integration.v9/v10/v11.asm).

lab-asm accepts the v0.13 forms (DOMAIN_V13 B1-B4) in normal mode. A frozen v0.9-v0.11 decoder must reject
their words as `unsupported`, and lab::v13::decode (integration/v13probe `asmdec`) must accept the same word
with fields equal to lab-asm's Item::ins13. Anything else stays a disagreement of the older check.
"""


def v13_form(probe13, word: str, text: str, old: dict) -> bool:
    if probe13 is None or old.get("A") != "ok" or old.get("D") != "unsupported" or old.get("W") != word.lower():
        return False
    r = probe13.ask(f"asmdec {word} {text}").split()
    res = dict(zip(r[0::2], r[1::2]))
    return res.get("A") == "ok" and res.get("W") == word.lower() and res.get("D") == "ok" and res.get("F") == "eq"
