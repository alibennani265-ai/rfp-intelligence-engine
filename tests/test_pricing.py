from rfp_engine.analysis.pricing import (
    Task,
    assign_filiere,
    build_pricing,
    is_support_task,
    parse_complexity,
)

HISTORY = {"jeh_moyen": 12.0, "par_bu": {"Ingénierie": 10.0, "Digital & Data": 14.0}}


def test_writing_presenting_and_meetings_belong_to_framing_and_closing():
    for title in ("Rédaction de la note présentant les résultats", "Rédiger les rapports sous Word",
                  "Création de la présentation PowerPoint", "Réunion de restitution aux élus"):
        assert is_support_task(title)
    assert not is_support_task("Modélisation hydraulique du ruissellement")


def test_filiere_comes_from_the_task_vocabulary():
    assert assign_filiere("Simulation des écoulements et des crues", "SN") == "MF2E"
    assert assign_filiere("Développement de l'application web", "MF2E") == "SN"
    assert assign_filiere("Cartographie des parcelles", "MF2E") == "MF2E"  # défaut : filière du dossier
    # mots ambigus : une carte QGIS n'est pas une carte électronique, un site pas un site web
    assert assign_filiere("Production des cartes et graphiques des résultats sous QGIS", "MF2E") == "MF2E"
    assert assign_filiere("Analyse des zones de ruissellement et des sites à aménager", "MF2E") == "MF2E"
    assert assign_filiere("Conception de la carte électronique du capteur", "MF2E") == "3EA"


def test_complexity_parsing_is_tolerant():
    assert parse_complexity("Complexe") == "complexe"
    assert parse_complexity("faible") == "simple"
    assert parse_complexity(None) == "moyenne"


def test_the_dampierre_case_stays_realistic():
    tasks = [
        Task("Analyse des axes de ruissellement", "moyenne"),
        Task("Modélisation hydraulique et calage sur la crue de 2016", "complexe"),
        Task("Simulation des 8 talus avec et sans aménagement", "complexe"),
        Task("Volumes de rétention et de terre", "moyenne"),
        Task("Rédaction de la note présentant les résultats", "moyenne"),
        Task("Rédaction des rapports sous format Word", "moyenne"),
        Task("Création de la présentation PowerPoint", "simple"),
    ]
    pricing = build_pricing(tasks, weeks=8.0, budget_ht=None, main_filiere="MF2E", history=HISTORY)
    assert pricing.total_jeh == 14 and pricing.piloting_jeh == 2  # 12 JEH techniques + cadrage + restitution
    assert pricing.price_ht == 7000 and (pricing.jeh_low, pricing.jeh_high) == (11, 19)
    assert (pricing.structure_fee_ht, pricing.total_ht) == (350, 7350)  # frais de structure de 5 %
    assert any("7 350 € HT au total" in note for note in pricing.notes)
    assert pricing.team == {"MF2E": 2} and pricing.consultants == 2
    assert len(pricing.excluded) == 3
    assert any("Historique N7 : 10 JEH" in note for note in pricing.notes)


def test_overload_and_history_alerts():
    tasks = [Task(f"Développement du module {i}", "complexe") for i in range(10)]
    pricing = build_pricing(tasks, weeks=4.0, budget_ht=None, main_filiere="SN", history=HISTORY)
    assert pricing.total_jeh == 42 and pricing.consultants > 4
    assert any("intervenants" in note and "négocier" in note for note in pricing.notes)
    assert any("au-dessus de l'historique" in note for note in pricing.notes)


def test_team_has_one_person_per_filiere_without_deadline():
    tasks = [Task("Capteurs et carte électronique", "moyenne"), Task("Application web de suivi", "moyenne")]
    pricing = build_pricing(tasks, weeks=None, budget_ht=None, main_filiere="SN")
    assert pricing.team == {"3EA": 1, "SN": 1} and pricing.consultants is None
