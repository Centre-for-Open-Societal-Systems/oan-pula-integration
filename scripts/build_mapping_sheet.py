#!/usr/bin/env python3
"""The field map for ATI's review: docs/pula_oan_field_mapping.xlsx (Phase 0 deliverable)."""
import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).parent.parent
FIELDS = [
    ("source_metadata.farm_id", "oan_fr_farmer_identity", "pula_id", "Head's id. At most 64 characters", "", "Q5"),
    ("additional_farmers[].source_metadata.farm_id, then .reference_id, then .membership_reference_id",
     "oan_fr_farmer_identity", "pula_id",
     "Live samples put the HEAD's reference in membership_reference_id, so it comes last", "", "Q5"),
    ("farmer.national_id (uid, fan)", "oan_fr_farmer_identity", "foundational_id", "12 or 16 digits", "", ""),
    ("farmer.national_id (rid, fayda_qr)", "oan_fr_farmer_identity", "rid",
     "29 digits. fayda_qr appears in live samples but not in the API guide", "", "Q12"),
    ("(derived)", "oan_fr_farmer_identity", "has_national_id", "True for uid/fan", "", ""),
    ("(constant)", "oan_fr_farmer_identity", "import_source", "PULA", "", ""),
    ("submission.enumerator.name", "oan_fr_farmer_identity", "enumerator_name", "Required", "", ""),
    ("submission.enumerator.external_id", "oan_fr_farmer_identity", "enumerator_user_id", "Optional", "", ""),
    ("submission.submitted_at", "oan_fr_farmer_identity", "data_collection_date", "Date part", "", ""),
    ("names.english.given/family/grandfather", "oan_fr_farmer_name", "first_name/middle_name/last_name",
     "Own / father / grandfather", "", ""),
    ("names.amharic.* or names.other.* or names.<language>.*", "oan_fr_farmer_name",
     "first_name_local/middle_name_local/last_name_local",
     "Amharic and Tigrinya must be Ge'ez script (OAN rule)", "", "Q11"),
    ("location.primary_language_code", "oan_fr_farmer_name", "language_spoken, local_language", "", "LANGUAGE", ""),
    ("demographics.gender", "oan_fr_farmer_personal_details", "gender", "", "GENDER", ""),
    ("demographics.birthdate / .age", "oan_fr_farmer_personal_details", "birth_date / estimated_age",
     "Birth date if sent, otherwise age 15-100; never both", "", ""),
    ("demographics.marital_status", "oan_fr_farmer_personal_details", "marital_status", "", "MARITAL_STATUS", ""),
    ("livelihood.farming_type", "oan_fr_farmer_personal_details", "farming_type", "", "FARMING_TYPE", ""),
    ("contact.has_personal_phone", "oan_fr_farmer_personal_details", "has_personal_phone", "", "", ""),
    ("contact.email", "oan_fr_farmer_personal_details", "emails", "", "", ""),
    ("contact.phones[]", "oan_fr_farmer_phones", "phone_number, phone_type, country_code, is_primary",
     "9 national digits, deduped; invalid numbers dropped with a warning; at least one valid", "", ""),
    ("demographics.education", "oan_fr_farmer_socio_and_health", "education_level",
     "Anything starting intermediary counts as intermediary", "EDUCATION_LEVEL", "Q4"),
    ("livelihood.income_sources[]", "oan_fr_farmer_socio_and_health", "income_sources, source_of_income",
     "mixed_farming becomes crop + livestock; scalar only when exactly one", "SOURCE_OF_INCOME", "Q4"),
    ("livelihood.other_income_source", "oan_fr_farmer_socio_and_health", "source_of_income_other", "", "", ""),
    ("demographics.is_psnp_user", "oan_fr_farmer_socio_and_health", "is_psnp_user", "Required", "", ""),
    ("demographics.is_disabled", "oan_fr_farmer_socio_and_health", "disabled", "", "", ""),
    ("location.kebele_code (or woreda + kebele names)", "oan_fr_farmer_location",
     "geo_lowest_level_value_id, geo_code_hierarchy_json",
     "Code first, must sit under the woreda sent; unique name pair as fallback. Written as ETH-OAN P-codes", "crosswalk_geo", "Q3"),
    ("location.coordinates", "oan_fr_farmer_location", "longitude, latitude", "[lon, lat]; head only", "", ""),
    ("location.other_woreda / other_kebele", "(none)", "(none)", "Gap: kept in the ledger only", "", ""),
    ("production.land_information[].land_id", "oan_fr_farmer_land", "land_id",
     "At most 50; required for owned land", "", ""),
    ("...ownership_type", "oan_fr_farmer_land", "land_ownership_type",
     "family_gift has no target and is refused", "LAND_OWNERSHIP_TYPE", "Q4"),
    ("...total_land_area", "oan_fr_farmer_land", "land_size, unit=HECTARE", "At least 0.01. Null is refused", "", "Q13"),
    ("...kebele_code / kebele", "oan_fr_farmer_land", "land_kebele", "Kebele name, at most 100", "", ""),
    ("...land_certificate_image", "oan_fr_farmer_land", "certificate_storage_id",
     "Embedded file; a failed file leaves the land without one, with a warning", "", ""),
    ("...narlais_match", "(none)", "(none)", "Gap: dropped", "", "Q7"),
    ("production.crop_information[]", "oan_intake_fr_farmer_crops", "commodity, planted_date, end_use",
     "Attached to the first land; duplicates merged", "CROP_COMMODITY", "Q6"),
    ("production.livestock_information[]", "oan_intake_fr_farmer_livestocks", "livestock_type, head_count",
     "Attached to the first land; duplicate types summed", "LIVESTOCK_TYPE", "Q6"),
    ("production.inputs.uses_*", "oan_intake_fr_farmer_farm_input", "*_use", "One row, first land", "", "Q6"),
    ("production.machinery", "oan_intake_fr_farmer_farm_input", "access_to_machinery, machinery_types",
     "Unknown types dropped with a warning", "FARM_MACHINERY", ""),
    ("production.finance", "oan_intake_fr_farmer_farm_input", "access_to_finance, finance_access_types", "",
     "FINANCE_ACCESS", ""),
    ("production.crop_water_sources / livestock_water_sources", "oan_intake_fr_farmer_farm_input",
     "water_sources / livestock_water_sources", "", "WATER_SOURCE", ""),
    ("memberships.primary_cooperative / cooperative_union", "oan_fr_farmer_membership",
     "is_*_member, *_name", "other_name, otherwise the code", "", ""),
    ("memberships.farmer_cluster", "oan_fr_farmer_membership",
     "is_farmer_cluster_member, farmer_cluster_role, primary_commodity", "", "CROP_COMMODITY", ""),
    ("household.is_household_head", "fr_farmer_household_lookup", "is_household_head",
     "The household link is set at write time", "", ""),
    ("household.registration_links.member_reference_id", "(message) head_pula_id", "",
     "Required for a non-head; matched on the head's farm_id or reference_id", "", "Q5"),
    ("head + additional_farmers[] + other_household_members[]", "hh_members",
     "names, gender, birth_date, is_head, relationship_to_the_head",
     "other_household_members birthdates are Ethiopian calendar and converted", "RELATIONSHIP", ""),
    ("(derived from the roster)", "oan_hh_information",
     "household_head, size_of_group, number_of_male/female_members",
     "household.summary is only compared, with a warning", "", ""),
    ("survey_images[] label farmer_photo", "oan_fr_farmer_photo", "record_image_document_id", "Other labels are dropped", "", "Q7"),
]


def header(sheet, columns):
    sheet.append(columns)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="173F31")
    sheet.freeze_panes = "A2"


def main():
    book = Workbook()
    fields = book.active
    fields.title = "Field map"
    header(fields, ["Pula path", "OAN section", "OAN field", "Rule", "Code list", "Open question",
                    "ATI sign-off"])
    for row in FIELDS:
        fields.append([*row, ""])
    for column, width in zip("ABCDEFG", (48, 32, 38, 56, 22, 12, 12), strict=True):
        fields.column_dimensions[column].width = width
    for row in fields.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    codes = book.create_sheet("Code crosswalk")
    header(codes, ["Attribute", "Pula code", "MDS value code", "Evidence", "ATI sign-off"])
    with (ROOT / "data/crosswalk_codes.draft.csv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            codes.append([row["attribute_id"], row["pula_code"], row["mds_value_code"], row["note"], ""])
            if "sign-off" in row["note"]:
                for cell in codes[codes.max_row]:
                    cell.fill = PatternFill("solid", fgColor="FFF2CC")
    for column, width in zip("ABCDE", (24, 26, 32, 56, 12), strict=True):
        codes.column_dimensions[column].width = width
    book.save(ROOT / "docs/pula_oan_field_mapping.xlsx")
    print(f"fields={len(FIELDS)} codes={codes.max_row - 1}")


if __name__ == "__main__":
    main()
