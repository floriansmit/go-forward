from badlands_las_facies import LEGEND, REGIONAL, detailed_curve, model_codes, regional_curve, regional_model_codes


def test_petrel_codes_are_template_specific():
    names = {"1": "FA1a Offshore", "2": "FA1b Offshore transition", "3": "FA2a Lower shoreface",
             "4": "FA2b Middle and upper shoreface", "5": "FA3a Lagoon", "6": "FA3b Tidal flats and channels",
             "8": "FA4a Fluvial", "9": "FA4b Fluvial, tidal influenced", "10": "FA5 Floodplain, lacustrine"}
    assert model_codes(names) == {0: 1, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 6: 9, 7: 8, 8: 10}
    assert regional_model_codes(names) == {1: 0, 2: 0, 3: 1, 4: 1, 5: 2, 6: 2, 8: 4, 10: 5}
    assert REGIONAL[6][0] == "FA6 Delta front, channels"
    assert LEGEND[6][0] == "FA4b Fluvial, tidal influenced"
    assert detailed_curve("DEPFAC", "Depositional Facies Detailed")
    assert regional_curve("Depositional facies_Regional")
    assert model_codes({"11": "Chalk", "12": "None"}) == {10: 11}
    assert regional_model_codes({"11": "FA Estuarine", "12": "FA8 Paralic"}) == {11: 3, 12: 8}
