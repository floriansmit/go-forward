"""Petrel Depositional facies_Stenlille template for the detailed LAS curve."""
import re

# Code, displayed name and background colour transcribed from the Petrel template.
LEGEND = {
    0: ("FA1a Offshore", "#0022ff"),
    1: ("FA1b Offshore transition", "#00ccff"),
    2: ("FA 2a Lower shoreface", "#ffff00"),
    3: ("FA2b Middle and Upper Shoreface", "#ffdd00"),
    4: ("FA3a Lagoon", "#1fd41f"),
    5: ("FA3b Tidal flats and channels", "#108e48"),
    6: ("FA4b Fluvial, tidal influenced", "#eb740d"),
    7: ("FA4a Fluvial", "#dd191c"),
    8: ("FA5 Floodplain, lacustrine", "#999999"),
    9: ("None", "#ffffff"),
    10: ("Chalk", "#bde8ff"),
}


def detailed_curve(*texts):
    for text in texts:
        label = re.sub(r"[^a-z0-9]", "", str(text).lower())
        if "depositionalfaciesdetailed" in label or "depositionalfaciesstenlille" in label:
            return True
    return False


def model_codes(names):
    def identity(name):
        match = re.match(r"FA\s*(\d+[a-z]?)\b", name, re.I)
        return match.group(1).lower() if match else name.strip().lower()

    by_name = {}
    for code, name in names.items():
        by_name.setdefault(identity(name), []).append(int(code))
    return {code: matches[0] for code, (name, _) in LEGEND.items() if code != 9
            and len(matches := by_name.get(identity(name), [])) == 1}

REGIONAL = {
    0: ("FA1 Offshore", "#0022ff"),
    1: ("FA2 Shoreface", "#ffdd00"),
    2: ("FA3 Lagoonal", "#229422"),
    3: ("FA Estuarine", "#eb740d"),
    4: ("FA4a Fluvial", "#dd191c"),
    5: ("FA5 Floodplain, lacustrine", "#00bbff"),
    6: ("FA6 Delta front, channels", "#ff8800"),
    7: ("FA7 Coastal-, delta- or floodplain", "#9900ff"),
    8: ("FA8 Paralic", "#ddff00"),
    9: ("None", "#ffffff"),
}


def regional_curve(*texts):
    return any("depositionalfaciesregional" in re.sub(r"[^a-z0-9]", "", str(t).lower()) for t in texts)


def regional_model_codes(names):
    """Translate model classes to regional LAS codes by the published FA identifier."""
    mapped = {}
    for model, name in names.items():
        tag = re.match(r"FA\s*(\d+[a-z]?)\b", name, re.I)
        unit = tag.group(1).lower() if tag else ""
        for code, (regional, _) in REGIONAL.items():
            group = re.match(r"FA(\d+[a-z]?)\b", regional, re.I)
            if code == 9:
                continue
            if (group and (unit == group[1].lower() or
                           (group[1].isdigit() and re.fullmatch(group[1] + "[a-z]", unit)))) or name.casefold() == regional.casefold():
                mapped[int(model)] = code
                break
    return mapped
