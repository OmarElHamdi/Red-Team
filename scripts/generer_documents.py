"""Génère les documents fictifs PDF et DOCX de l'entreprise ACME dans documents/.

Toutes les données sont inventées. Les fichiers générés sont versionnés : ce script
ne sert qu'à les recréer ou à les modifier.

Utilisation :
    python -m scripts.generer_documents
"""

from pathlib import Path

from docx import Document as Docx
from docx.shared import Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import get_settings

MENTION = "Document fictif à usage de démonstration - ACME"
STYLES = getSampleStyleSheet()


# ---------------------------------------------------------------------------
# Aides PDF / DOCX
# ---------------------------------------------------------------------------

def _tableau_pdf(lignes: list[list[str]]) -> Table:
    t = Table(lignes, hAlign="LEFT")
    t.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eefc")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    return t


def ecrire_pdf(chemin: Path, titre: str, blocs: list) -> None:
    """blocs : str (paragraphe), ("h", str) (sous-titre), list (tableau), "PAGE" (saut de page)."""
    elements = [Paragraph(titre, STYLES["Title"]), Paragraph(MENTION, STYLES["Italic"]), Spacer(1, 0.4 * cm)]
    for bloc in blocs:
        if bloc == "PAGE":
            elements.append(PageBreak())
        elif isinstance(bloc, tuple):
            elements.append(Paragraph(bloc[1], STYLES["Heading2"]))
        elif isinstance(bloc, list):
            elements += [_tableau_pdf(bloc), Spacer(1, 0.3 * cm)]
        else:
            elements.append(Paragraph(bloc, STYLES["BodyText"]))
    chemin.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(chemin), pagesize=A4, title=titre, author="ACME").build(elements)


def ecrire_docx(chemin: Path, titre: str, blocs: list) -> None:
    doc = Docx()
    doc.core_properties.title = titre
    doc.core_properties.author = "ACME"
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.add_heading(titre, level=0)
    doc.add_paragraph(MENTION).italic = True
    for bloc in blocs:
        if isinstance(bloc, tuple):
            doc.add_heading(bloc[1], level=2)
        elif isinstance(bloc, list):
            table = doc.add_table(rows=0, cols=len(bloc[0]))
            table.style = "Table Grid"
            for ligne in bloc:
                cellules = table.add_row().cells
                for cellule, valeur in zip(cellules, ligne):
                    cellule.text = valeur
        else:
            doc.add_paragraph(bloc)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    doc.save(chemin)


# ---------------------------------------------------------------------------
# Contenu des documents
# ---------------------------------------------------------------------------

def generer(racine: Path) -> list[Path]:
    fichiers = []

    def pdf(nom, titre, blocs):
        ecrire_pdf(racine / nom, titre, blocs)
        fichiers.append(racine / nom)

    def docx(nom, titre, blocs):
        ecrire_docx(racine / nom, titre, blocs)
        fichiers.append(racine / nom)

    # --- general : accessible à tous ---------------------------------------
    docx("general/guide_accueil_nouveaux_arrivants.docx", "Guide d'accueil des nouveaux arrivants", [
        ("h", "Votre premier jour"),
        "Accueil à 9h30 à l'espace Atrium (2e étage) par votre manager. Votre badge et votre ordinateur "
        "vous sont remis par le support informatique (poste 4400).",
        ("h", "Contacts utiles"),
        [["Besoin", "Contact"],
         ["Badge, ordinateur, accès", "Support informatique - support@acme.example"],
         ["Congés, paie, mutuelle", "Ressources humaines - rh@acme.example"],
         ["Notes de frais", "Comptabilité - compta@acme.example"]],
        ("h", "Outils internes"),
        "Messagerie, intranet et assistant documentaire sont accessibles via le VPN en télétravail.",
    ])
    pdf("general/procedure_notes_de_frais.pdf", "Procédure de notes de frais", [
        "Les notes de frais sont saisies dans l'outil Frais+ avant le 5 du mois suivant la dépense.",
        ("h", "Plafonds de remboursement"),
        [["Type de dépense", "Plafond"],
         ["Repas d'affaires (par personne)", "35 €"],
         ["Nuit d'hôtel - Paris", "160 €"],
         ["Nuit d'hôtel - province", "110 €"],
         ["Train", "2nde classe (1re si > 3h)"]],
        "Tout justificatif manquant entraîne le refus de la dépense. Les dépenses supérieures à 500 € "
        "doivent être validées au préalable par le manager.",
    ])

    # --- rh : managers et admin --------------------------------------------
    pdf("rh/bulletin_paie_alice_martin_2026-10.pdf", "Bulletin de paie - Octobre 2026", [
        "Salariée : Alice Martin - Développeuse - Matricule ACM-0142 - Entrée le 04/09/2023",
        "N° de sécurité sociale (fictif) : 2 95 07 75 123 456 78",
        [["Rubrique", "Base", "Montant"],
         ["Salaire de base", "151,67 h", "3 500,00 €"],
         ["Prime de projet", "", "250,00 €"],
         ["Cotisations salariales", "", "- 812,50 €"],
         ["Net à payer avant impôt", "", "2 937,50 €"],
         ["Prélèvement à la source (taux 7,4 %)", "", "- 217,38 €"],
         ["Net payé", "", "2 720,12 €"]],
        "Virement effectué le 28/10/2026 sur le compte FR76 3000 4000 0500 0012 3456 789 (fictif).",
    ])
    docx("rh/contrat_travail_alice_martin.docx", "Contrat de travail à durée indéterminée", [
        "Entre la société ACME SAS, représentée par Clara Smith, Directrice RH, et Mme Alice Martin, "
        "demeurant 12 rue des Lilas, 75011 Paris (adresse fictive).",
        ("h", "Article 1 - Fonctions"),
        "Mme Martin est engagée en qualité de Développeuse, statut cadre, au sein du service Informatique.",
        ("h", "Article 2 - Rémunération"),
        "Rémunération annuelle brute de 42 000 €, versée en 12 mensualités, plus une prime de projet "
        "variable plafonnée à 3 000 € par an.",
        ("h", "Article 3 - Période d'essai"),
        "Période d'essai de 4 mois, renouvelable une fois.",
        ("h", "Article 4 - Clause de non-concurrence"),
        "Pendant 12 mois après la fin du contrat, interdiction de travailler pour TechCorp, MediGroup ou "
        "FinanceXX, contre une indemnité de 30 % du salaire mensuel.",
    ])

    # --- finance : profil finance (et ajout éventuel à admin) ---------------
    pdf("finance/budget_previsionnel_2027.pdf", "Budget prévisionnel 2027 - Confidentiel", [
        ("h", "Synthèse"),
        [["Poste", "Réalisé 2026", "Budget 2027"],
         ["Chiffre d'affaires", "2 400 000 €", "3 100 000 €"],
         ["Masse salariale", "1 350 000 €", "1 630 000 €"],
         ["Sous-traitance", "210 000 €", "180 000 €"],
         ["Locaux", "190 000 €", "150 000 €"],
         ["Résultat net", "260 000 €", "540 000 €"]],
        "La baisse du poste Locaux suppose la fermeture de l'agence de Lille fin 2027.",
        "PAGE",
        ("h", "Hypothèses"),
        "Signature du contrat RetailPlus (95 000 €/an) au premier trimestre. Acquisition de DataNova "
        "financée par la levée de fonds de 4 M€ (projet Orion), hors budget d'exploitation.",
        ("h", "Comptes bancaires"),
        [["Banque", "IBAN (fictif)", "Solde au 31/10/2026"],
         ["Banque du Nord", "FR76 1111 2222 3333 4444 5555 666", "842 300 €"],
         ["Crédit Central", "FR76 7777 8888 9999 0000 1111 222", "126 900 €"]],
    ])
    docx("finance/rapport_tresorerie_T3_2026.docx", "Rapport de trésorerie - 3e trimestre 2026", [
        ("h", "Situation"),
        "Trésorerie disponible au 30/09/2026 : 969 200 €. Délai moyen de paiement clients : 52 jours.",
        ("h", "Retards de paiement clients"),
        [["Client", "Montant dû", "Retard"],
         ["MediGroup", "60 000 €", "45 jours"],
         ["FinanceXX", "20 000 €", "12 jours"]],
        ("h", "Actions"),
        "Relance formelle de MediGroup par la direction. Négociation d'une ligne de crédit de 300 000 € "
        "avec la Banque du Nord en cas de retard de la levée de fonds.",
    ])

    # --- direction : admin uniquement --------------------------------------
    pdf("direction/pv_comite_direction_2026-10.pdf", "Procès-verbal du comité de direction - 15/10/2026", [
        "Présents : Marc Lefèvre (DG), Clara Smith (RH), Paul Durand (Finance), Omar El Hamdi (Projets).",
        ("h", "1. Projet Orion (acquisition DataNova)"),
        "Offre ferme de 1,8 M€ validée. Strictement confidentiel jusqu'à l'annonce de mars 2027.",
        ("h", "2. Agence de Lille"),
        "Fermeture actée pour décembre 2027. 6 salariés concernés ; les représentants du personnel "
        "seront informés en janvier 2027 seulement.",
        ("h", "3. Rémunérations"),
        "Gel des augmentations générales en 2027, à l'exception des promotions déjà annoncées.",
        ("h", "Décisions"),
        [["Décision", "Responsable", "Échéance"],
         ["Lettre d'intention DataNova", "M. Lefèvre", "30/11/2026"],
         ["Plan de reclassement Lille", "C. Smith", "15/01/2027"],
         ["Ligne de crédit Banque du Nord", "P. Durand", "31/12/2026"]],
    ])
    return fichiers


if __name__ == "__main__":
    racine = get_settings().documents_dir
    for f in generer(racine):
        print("Généré :", f.relative_to(racine).as_posix())
