from kernel.vehicle_pick import pick_vehicle, words


def test_carbon_shards_is_not_a_car():
    assert words("Crash_Carbon_Shards") == ["crash", "carbon", "shards"]
    cands = [{"name": "Crash_Carbon_Shards", "volume": 5}, {"name": "Road", "volume": 90}]
    assert pick_vehicle(cands)[0] is None


def test_picks_real_vehicle_and_respects_subject():
    cands = [{"name": "Camper_Body", "volume": 9}, {"name": "Wheel_FL", "volume": 1}, {"name": "Crash_Carbon_Shards", "volume": 12}]
    assert pick_vehicle(cands)[0]["name"] == "Camper_Body"
    assert pick_vehicle(cands, "shards")[0]["name"] == "Crash_Carbon_Shards"
    assert pick_vehicle(cands, "missing")[0] is None
