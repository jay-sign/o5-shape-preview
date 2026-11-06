import json
from pathlib import Path

p = Path(r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects")
registry_file = Path(r"C:\Users\91907\AppData\Local\o5-shape-preview\projects_registry.json")

CLEAN_NAMES = {
    "beach__140119": "Smuggler's Cove",
    "cartoon_style_european_village_blue__7af67f": "Val-de-Soleil Village",
    "cat__d82164": "Rooftop Haven of the Sunlit Felines",
    "european_village_anime_style_super__6c7aa5": "Val d'Orée-sur-l'Aube",
    "eurpean_town_long_grass_everywhere__e62952": "European Anime Town with Long Grass",
    "exact_match_reference_smooth_rolling__0120ad": "Smooth Rolling Dunes & Hills",
    "exact_matching_sci_spaceship_interior__16742a": "Deep Space Spaceship Interior",
    "hairy_ball_cosim_colors_blue__f74cce": "Cosmic Hairy Ball",
    "little_hillside_town_rain_narrow__a98b6b": "Hillside Town After Rain",
    "minimlist_style_anime_standing_long__d54104": "Golden Hour Minimalist Anime",
    "realist_jungle_river_photo_other__e06ecb": "Equatorial Jungle River",
    "recreate_attached_reference_environment_accurately__86f0ac": "Subterranean Troglodyte Vault",
    "recreate_attached_reference_image_accurately__97f911": "Ultra-Luxury Living Space",
    "recreate_attached_reference_image_accurately__ef66a2": "Modern Architectural Living Room",
    "small_european_village_early_summer__912349": "Early Summer European Village (A)",
    "small_european_village_early_summer__c09068": "Early Summer European Village (B)",
    "tiny_countryside_train_station_surrounded__dd0bb6": "Hana-Zaka Countryside Train Station",
    "tree_anime_style_noon__070a54": "Anime Hero Tree at High Noon",
    "warm_school_classroom_quiet_afternoon__278d4a": "Warm Classroom Quiet Afternoon (1)",
    "warm_school_classroom_quiet_afternoon__2c3206": "Warm Classroom Quiet Afternoon (2)",
    "warm_school_classroom_quiet_afternoon__909a86": "Warm Classroom Quiet Afternoon (3)"
}

for slug, name in CLEAN_NAMES.items():
    pj = p / slug / "project.json"
    if pj.is_file():
        try:
            data = json.loads(pj.read_text(encoding="utf-8"))
            data["name"] = name
            pj.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except Exception as e:
            print("Error updating", slug, e)

# Also update registry
if registry_file.is_file():
    try:
        reg = json.loads(registry_file.read_text(encoding="utf-8"))
        for item in reg.get("projects", []):
            s = item.get("slug")
            if s in CLEAN_NAMES:
                item["name"] = CLEAN_NAMES[s]
        registry_file.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("Updated projects_registry.json successfully.")
    except Exception as e:
        print("Error updating registry:", e)

print("Updated all 21 project titles with clean human-readable names.")
