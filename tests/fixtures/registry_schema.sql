CREATE TABLE public.g2p_intake_form_farmers (
    submission_id uuid NOT NULL,
    application_reference character varying,
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    foundational_id character varying,
    first_name character varying,
    middle_name character varying,
    last_name character varying,
    given_name character varying,
    prefix character varying,
    suffix character varying,
    gender character varying,
    birth_date date,
    phone_numbers jsonb,
    emails jsonb,
    marital_status character varying,
    occupation character varying,
    income_level character varying,
    language_code character varying,
    education_level character varying,
    registration_date date,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    estimated_age integer,
    has_personal_phone boolean,
    disabled boolean,
    disability_type character varying,
    disability_severity character varying,
    source_of_income character varying,
    source_of_income_other character varying,
    language_spoken character varying,
    national_id_masked character varying,
    income_sources json,
    first_name_local character varying,
    middle_name_local character varying,
    last_name_local character varying,
    local_name_from_fayda boolean,
    email character varying,
    is_psnp_user boolean,
    birth_date_ec character varying,
    local_language character varying,
    is_household_head boolean,
    rid character varying,
    odk_farmer_id character varying,
    pula_id character varying,
    enumerator_name character varying,
    enumerator_user_id character varying,
    data_collection_date date,
    enumerator_latitude numeric(10,7),
    enumerator_longitude numeric(10,7),
    enumerator_altitude numeric(10,2),
    enumerator_accuracy numeric(10,2),
    total_land_area numeric(16,6),
    total_land_owned_area numeric(16,6),
    total_land_rent_area numeric(16,6),
    total_land_crop_sharing_area numeric(16,6),
    land_ownership character varying,
    region_name character varying,
    zone_name character varying,
    woreda_name character varying,
    kebele_name character varying,
    has_national_id boolean,
    is_farmer boolean,
    farming_type character varying,
    father_first_name character varying,
    father_middle_name character varying,
    father_last_name character varying,
    import_source character varying,
    odk_instance_id character varying,
    is_duplicated boolean,
    legacy_state character varying,
    identity_document_type character varying,
    land_document_type character varying,
    farmer_document_type character varying,
    bank_document_type character varying,
    representative_document_type character varying,
    other_document_purpose character varying,
    other_document_name character varying
);
CREATE TABLE public.g2p_intake_form_submissions (
    submission_id uuid NOT NULL,
    application_reference character varying NOT NULL,
    form_id character varying NOT NULL,
    register_id character varying NOT NULL,
    draft_status character varying NOT NULL,
    approval_status character varying NOT NULL,
    approved_by character varying,
    approved_at timestamp without time zone,
    remarks text,
    finalized_at timestamp without time zone,
    first_created_at timestamp without time zone NOT NULL,
    last_updated_at timestamp without time zone,
    created_by character varying NOT NULL,
    submission_source character varying NOT NULL,
    partner_id character varying,
    register_ingest_process_status character varying NOT NULL,
    register_ingest_processed_timestamp timestamp without time zone,
    register_ingest_process_attempts integer NOT NULL,
    register_ingest_process_last_error_code text,
    number_of_verifications_required integer NOT NULL,
    number_of_verifications_done integer NOT NULL,
    deduplication_status_vs_intake_forms character varying NOT NULL,
    deduplication_intake_forms_process_timestamp timestamp without time zone,
    deduplication_intake_forms_attempts integer NOT NULL,
    deduplication_intake_forms_error text,
    deduplication_status_vs_register character varying NOT NULL,
    deduplication_register_process_timestamp timestamp without time zone,
    deduplication_register_forms_attempts integer NOT NULL,
    deduplication_register_error text,
    awe_request_id character varying,
    awe_request_status_summary text
);
CREATE TABLE public.g2p_intake_form_ui_tab_sections (
    tab_section_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    section_order integer NOT NULL
);
CREATE TABLE public.g2p_intake_form_ui_tabs (
    tab_id character varying NOT NULL,
    form_id character varying NOT NULL,
    tab_label character varying NOT NULL,
    tab_order integer NOT NULL
);
CREATE TABLE public.g2p_register_crops (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    commodity character varying,
    planted_date date,
    season character varying,
    end_use character varying,
    water_sources json,
    planted_date_ec character varying,
    is_diseased boolean,
    disease_type character varying
);
CREATE TABLE public.g2p_register_definitions (
    register_id character varying NOT NULL,
    register_mnemonic character varying NOT NULL,
    register_subject character varying,
    register_description text,
    master_register_id character varying,
    register_rank integer,
    functional_id_generation_required boolean NOT NULL,
    register_purpose character varying NOT NULL,
    program_id character varying,
    program_mnemonic character varying,
    register_icon text,
    has_image boolean NOT NULL,
    dedup_is_enabled boolean NOT NULL,
    dedup_threshold_score double precision,
    completion_score_required boolean NOT NULL,
    outgest_applicable boolean NOT NULL,
    requires_registrant_authentication boolean NOT NULL,
    registrant_authentication_validity_days integer,
    registrant_re_auth_warning_days_before integer
);
CREATE TABLE public.g2p_register_farm_inputs (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    fertilizer_use boolean,
    pesticide_use boolean,
    insecticide_use boolean,
    improved_seed_use boolean,
    water_source character varying,
    access_to_machinery boolean,
    access_to_finance boolean,
    water_sources json,
    livestock_water_sources json,
    machinery_types json,
    finance_access_types json,
    livestock_water_source character varying,
    irrigation_type character varying,
    machinery_type character varying,
    finance_access_type character varying,
    amount_fertilizer_utilized numeric(12,3),
    amount_pesticide_utilized numeric(12,3),
    amount_insecticide_utilized numeric(12,3),
    amount_improved_seed_utilized numeric(12,3)
);
CREATE TABLE public.g2p_register_farmer_phones (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    phone_type character varying,
    phone_number character varying,
    country_code character varying,
    is_primary boolean,
    phone_e164 character varying
);
CREATE TABLE public.g2p_register_farmers (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    foundational_id character varying,
    first_name character varying,
    middle_name character varying,
    last_name character varying,
    given_name character varying,
    prefix character varying,
    suffix character varying,
    gender character varying,
    birth_date date,
    phone_numbers jsonb,
    emails jsonb,
    marital_status character varying,
    occupation character varying,
    income_level character varying,
    language_code character varying,
    education_level character varying,
    registration_date date,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    estimated_age integer,
    has_personal_phone boolean,
    disabled boolean,
    disability_type character varying,
    disability_severity character varying,
    source_of_income character varying,
    source_of_income_other character varying,
    language_spoken character varying,
    national_id_masked character varying,
    income_sources json,
    first_name_local character varying,
    middle_name_local character varying,
    last_name_local character varying,
    local_name_from_fayda boolean,
    email character varying,
    is_psnp_user boolean,
    birth_date_ec character varying,
    local_language character varying,
    is_household_head boolean,
    rid character varying,
    odk_farmer_id character varying,
    pula_id character varying,
    enumerator_name character varying,
    enumerator_user_id character varying,
    data_collection_date date,
    enumerator_latitude numeric(10,7),
    enumerator_longitude numeric(10,7),
    enumerator_altitude numeric(10,2),
    enumerator_accuracy numeric(10,2),
    total_land_area numeric(16,6),
    total_land_owned_area numeric(16,6),
    total_land_rent_area numeric(16,6),
    total_land_crop_sharing_area numeric(16,6),
    land_ownership character varying,
    region_name character varying,
    zone_name character varying,
    woreda_name character varying,
    kebele_name character varying,
    has_national_id boolean,
    is_farmer boolean,
    farming_type character varying,
    father_first_name character varying,
    father_middle_name character varying,
    father_last_name character varying,
    import_source character varying,
    odk_instance_id character varying,
    is_duplicated boolean,
    legacy_state character varying,
    identity_document_type character varying,
    land_document_type character varying,
    farmer_document_type character varying,
    bank_document_type character varying,
    representative_document_type character varying,
    other_document_purpose character varying,
    other_document_name character varying,
    last_authentication_id character varying,
    last_authenticated_at timestamp without time zone,
    last_authentication_status character varying,
    authentication_expiry_at timestamp without time zone,
    authentication_expiry_notified boolean NOT NULL,
    authentication_token character varying
);
CREATE TABLE public.g2p_register_history_crops (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    commodity character varying,
    planted_date date,
    season character varying,
    end_use character varying,
    water_sources json,
    planted_date_ec character varying,
    is_diseased boolean,
    disease_type character varying
);
CREATE TABLE public.g2p_register_history_farm_inputs (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    fertilizer_use boolean,
    pesticide_use boolean,
    insecticide_use boolean,
    improved_seed_use boolean,
    water_source character varying,
    access_to_machinery boolean,
    access_to_finance boolean,
    water_sources json,
    livestock_water_sources json,
    machinery_types json,
    finance_access_types json,
    livestock_water_source character varying,
    irrigation_type character varying,
    machinery_type character varying,
    finance_access_type character varying,
    amount_fertilizer_utilized numeric(12,3),
    amount_pesticide_utilized numeric(12,3),
    amount_insecticide_utilized numeric(12,3),
    amount_improved_seed_utilized numeric(12,3)
);
CREATE TABLE public.g2p_register_history_farmer_phones (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    phone_type character varying,
    phone_number character varying,
    country_code character varying,
    is_primary boolean,
    phone_e164 character varying
);
CREATE TABLE public.g2p_register_history_farmers (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    foundational_id character varying,
    first_name character varying,
    middle_name character varying,
    last_name character varying,
    given_name character varying,
    prefix character varying,
    suffix character varying,
    gender character varying,
    birth_date date,
    phone_numbers jsonb,
    emails jsonb,
    marital_status character varying,
    occupation character varying,
    income_level character varying,
    language_code character varying,
    education_level character varying,
    registration_date date,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    estimated_age integer,
    has_personal_phone boolean,
    disabled boolean,
    disability_type character varying,
    disability_severity character varying,
    source_of_income character varying,
    source_of_income_other character varying,
    language_spoken character varying,
    national_id_masked character varying,
    income_sources json,
    first_name_local character varying,
    middle_name_local character varying,
    last_name_local character varying,
    local_name_from_fayda boolean,
    email character varying,
    is_psnp_user boolean,
    birth_date_ec character varying,
    local_language character varying,
    is_household_head boolean,
    rid character varying,
    odk_farmer_id character varying,
    pula_id character varying,
    enumerator_name character varying,
    enumerator_user_id character varying,
    data_collection_date date,
    enumerator_latitude numeric(10,7),
    enumerator_longitude numeric(10,7),
    enumerator_altitude numeric(10,2),
    enumerator_accuracy numeric(10,2),
    total_land_area numeric(16,6),
    total_land_owned_area numeric(16,6),
    total_land_rent_area numeric(16,6),
    total_land_crop_sharing_area numeric(16,6),
    land_ownership character varying,
    region_name character varying,
    zone_name character varying,
    woreda_name character varying,
    kebele_name character varying,
    has_national_id boolean,
    is_farmer boolean,
    farming_type character varying,
    father_first_name character varying,
    father_middle_name character varying,
    father_last_name character varying,
    import_source character varying,
    odk_instance_id character varying,
    is_duplicated boolean,
    legacy_state character varying,
    identity_document_type character varying,
    land_document_type character varying,
    farmer_document_type character varying,
    bank_document_type character varying,
    representative_document_type character varying,
    other_document_purpose character varying,
    other_document_name character varying
);
CREATE TABLE public.g2p_register_history_household_members (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    foundational_id character varying,
    first_name character varying,
    middle_name character varying,
    last_name character varying,
    given_name character varying,
    prefix character varying,
    suffix character varying,
    gender character varying,
    birth_date date,
    phone_numbers jsonb,
    emails jsonb,
    marital_status character varying,
    occupation character varying,
    income_level character varying,
    language_code character varying,
    education_level character varying,
    registration_date date,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    is_disabled boolean,
    is_head boolean,
    relationship_to_the_head character varying,
    odk_member_id character varying,
    birth_date_ec character varying,
    certificate_storage_id text,
    certificate_provided boolean
);
CREATE TABLE public.g2p_register_history_households (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    household_head character varying,
    size_of_group integer,
    number_of_children integer,
    number_of_elderly_members integer,
    number_of_female_members integer,
    number_of_male_members integer,
    other_land_owner boolean,
    father_included boolean,
    mother_included boolean,
    other_farmer_in_household boolean
);
CREATE TABLE public.g2p_register_history_lands (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    shape_type character varying,
    shape_coordinates_json jsonb,
    land_ownership_type character varying,
    certificate_storage_id text,
    land_size numeric,
    unit character varying,
    soil_fertility character varying,
    current_land_use character varying,
    farming_type character varying,
    year_of_acquisition integer,
    means_of_acquisition character varying,
    land_id character varying,
    remark text,
    land_kebele character varying,
    area_in_hectare numeric(16,6),
    certificate_provided boolean
);
CREATE TABLE public.g2p_register_history_livestocks (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    livestock_type character varying,
    breed character varying,
    head_count integer,
    livestock_system character varying,
    water_sources json,
    gender character varying,
    body_condition character varying,
    production_type character varying,
    collected_date date,
    collected_date_ec character varying,
    season character varying,
    is_diseased boolean,
    disease_type character varying
);
CREATE TABLE public.g2p_register_history_membership_details (
    history_record_id character varying NOT NULL,
    internal_record_id character varying NOT NULL,
    tab_id character varying NOT NULL,
    section_id character varying NOT NULL,
    change_request_id character varying,
    submission_id character varying,
    change_request_source character varying NOT NULL,
    is_primary_section boolean NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    subject_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    approved_by character varying NOT NULL,
    approved_at timestamp without time zone NOT NULL,
    is_primary_cooperative_member boolean,
    primary_cooperative_name character varying,
    is_cooperative_union_member boolean,
    cooperative_union_name character varying,
    is_farmer_cluster_member boolean,
    farmer_cluster_role character varying,
    primary_commodity character varying
);
CREATE TABLE public.g2p_register_household_members (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    foundational_id character varying,
    first_name character varying,
    middle_name character varying,
    last_name character varying,
    given_name character varying,
    prefix character varying,
    suffix character varying,
    gender character varying,
    birth_date date,
    phone_numbers jsonb,
    emails jsonb,
    marital_status character varying,
    occupation character varying,
    income_level character varying,
    language_code character varying,
    education_level character varying,
    registration_date date,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    is_disabled boolean,
    is_head boolean,
    relationship_to_the_head character varying,
    odk_member_id character varying,
    birth_date_ec character varying,
    certificate_storage_id text,
    certificate_provided boolean
);
CREATE TABLE public.g2p_register_households (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    household_head character varying,
    size_of_group integer,
    number_of_children integer,
    number_of_elderly_members integer,
    number_of_female_members integer,
    number_of_male_members integer,
    other_land_owner boolean,
    father_included boolean,
    mother_included boolean,
    other_farmer_in_household boolean
);
CREATE TABLE public.g2p_register_lands (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    latitude double precision,
    longitude double precision,
    altitude double precision,
    plus_code character varying,
    address_line_1 character varying,
    address_line_2 character varying,
    postal_code character varying,
    country_code character varying,
    geo_lowest_level_value_id character varying,
    geo_code_hierarchy_json jsonb,
    shape_type character varying,
    shape_coordinates_json jsonb,
    land_ownership_type character varying,
    certificate_storage_id text,
    land_size numeric,
    unit character varying,
    soil_fertility character varying,
    current_land_use character varying,
    farming_type character varying,
    year_of_acquisition integer,
    means_of_acquisition character varying,
    land_id character varying,
    remark text,
    land_kebele character varying,
    area_in_hectare numeric(16,6),
    certificate_provided boolean
);
CREATE TABLE public.g2p_register_livestocks (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    livestock_type character varying,
    breed character varying,
    head_count integer,
    livestock_system character varying,
    water_sources json,
    gender character varying,
    body_condition character varying,
    production_type character varying,
    collected_date date,
    collected_date_ec character varying,
    season character varying,
    is_diseased boolean,
    disease_type character varying
);
CREATE TABLE public.g2p_register_membership_details (
    internal_record_id character varying NOT NULL,
    functional_record_id character varying,
    link_internal_record_id character varying,
    link_foundational_id character varying,
    record_name character varying,
    record_image_document_id text,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_approved_at timestamp without time zone NOT NULL,
    last_approved_by character varying NOT NULL,
    search_text text,
    record_status character varying NOT NULL,
    record_status_reason character varying,
    is_primary_cooperative_member boolean,
    primary_cooperative_name character varying,
    is_cooperative_union_member boolean,
    cooperative_union_name character varying,
    is_farmer_cluster_member boolean,
    farmer_cluster_role character varying,
    primary_commodity character varying
);
CREATE TABLE public.g2p_register_sections (
    register_id character varying NOT NULL,
    section_id character varying NOT NULL,
    section_register_id character varying NOT NULL,
    is_core_section boolean NOT NULL,
    section_mnemonic character varying NOT NULL,
    section_description text,
    documents_required boolean NOT NULL,
    no_of_verifications_required integer NOT NULL,
    is_list boolean NOT NULL,
    section_weightage double precision NOT NULL,
    section_ui_schema jsonb,
    cr_auto_approve_for_bene_portal boolean NOT NULL,
    cr_auto_approve_for_agent_portal boolean NOT NULL,
    cr_auto_approve_for_staff_portal boolean NOT NULL,
    cr_auto_approve_for_partner boolean NOT NULL
);
CREATE TABLE public.g2p_registry_documents (
    document_id character varying NOT NULL,
    document_store_id character varying NOT NULL,
    bucket character varying(12) NOT NULL,
    source_filename character varying NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);
CREATE TABLE public.incoming_classified_data (
    ingest_id character varying NOT NULL,
    data_model_id character varying NOT NULL,
    partner_id character varying NOT NULL,
    register_id character varying NOT NULL,
    pipeline_action character varying NOT NULL,
    section_id character varying,
    internal_record_id character varying,
    change_request_id character varying,
    intake_form_id character varying,
    semantic_pattern_id character varying NOT NULL,
    classified_date_time timestamp without time zone NOT NULL,
    transformation_status character varying NOT NULL,
    transformation_date_time timestamp without time zone,
    transformation_number_of_attempts integer NOT NULL,
    transformation_latest_error_code character varying,
    ingestion_status character varying NOT NULL,
    ingestion_date_time timestamp without time zone,
    ingestion_number_of_attempts integer NOT NULL,
    ingestion_latest_error_code character varying,
    intake_form_submission_id character varying
);
CREATE TABLE public.incoming_raw_data (
    ingest_id character varying NOT NULL,
    partner_id character varying NOT NULL,
    data_model_id character varying NOT NULL,
    ingest_message_id character varying NOT NULL,
    ingest_correlation_id character varying NOT NULL,
    receipt_date_time timestamp without time zone NOT NULL,
    classification_status character varying NOT NULL,
    classification_date_time timestamp without time zone,
    classification_number_of_attempts integer NOT NULL,
    classification_latest_error_code character varying
);
ALTER TABLE ONLY public.g2p_intake_form_farmers
    ADD CONSTRAINT g2p_intake_form_farmers_pkey PRIMARY KEY (submission_id, internal_record_id);
ALTER TABLE ONLY public.g2p_intake_form_submissions
    ADD CONSTRAINT g2p_intake_form_submissions_pkey PRIMARY KEY (submission_id);
ALTER TABLE ONLY public.g2p_intake_form_ui_tab_sections
    ADD CONSTRAINT g2p_intake_form_ui_tab_sections_pkey PRIMARY KEY (tab_section_id);
ALTER TABLE ONLY public.g2p_intake_form_ui_tabs
    ADD CONSTRAINT g2p_intake_form_ui_tabs_pkey PRIMARY KEY (tab_id);
ALTER TABLE ONLY public.g2p_register_crops
    ADD CONSTRAINT g2p_register_crops_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_definitions
    ADD CONSTRAINT g2p_register_definitions_pkey PRIMARY KEY (register_id);
ALTER TABLE ONLY public.g2p_register_farm_inputs
    ADD CONSTRAINT g2p_register_farm_inputs_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_farmer_phones
    ADD CONSTRAINT g2p_register_farmer_phones_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_farmers
    ADD CONSTRAINT g2p_register_farmers_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_history_crops
    ADD CONSTRAINT g2p_register_history_crops_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_history_farm_inputs
    ADD CONSTRAINT g2p_register_history_farm_inputs_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_history_farmer_phones
    ADD CONSTRAINT g2p_register_history_farmer_phones_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_history_farmers
    ADD CONSTRAINT g2p_register_history_farmers_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_history_household_members
    ADD CONSTRAINT g2p_register_history_household_members_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_history_households
    ADD CONSTRAINT g2p_register_history_households_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_history_lands
    ADD CONSTRAINT g2p_register_history_lands_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_history_livestocks
    ADD CONSTRAINT g2p_register_history_livestocks_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_history_membership_details
    ADD CONSTRAINT g2p_register_history_membership_details_pkey PRIMARY KEY (history_record_id);
ALTER TABLE ONLY public.g2p_register_household_members
    ADD CONSTRAINT g2p_register_household_members_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_households
    ADD CONSTRAINT g2p_register_households_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_lands
    ADD CONSTRAINT g2p_register_lands_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_livestocks
    ADD CONSTRAINT g2p_register_livestocks_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_membership_details
    ADD CONSTRAINT g2p_register_membership_details_pkey PRIMARY KEY (internal_record_id);
ALTER TABLE ONLY public.g2p_register_sections
    ADD CONSTRAINT g2p_register_sections_pkey PRIMARY KEY (section_id);
ALTER TABLE ONLY public.g2p_registry_documents
    ADD CONSTRAINT g2p_registry_documents_pkey PRIMARY KEY (document_id);
ALTER TABLE ONLY public.incoming_classified_data
    ADD CONSTRAINT incoming_classified_data_pkey PRIMARY KEY (ingest_id);
ALTER TABLE ONLY public.incoming_raw_data
    ADD CONSTRAINT incoming_raw_data_pkey PRIMARY KEY (ingest_id);
CREATE INDEX ix_g2p_intake_form_farmers_application_reference ON public.g2p_intake_form_farmers USING btree (application_reference);
CREATE INDEX ix_g2p_intake_form_farmers_country_code ON public.g2p_intake_form_farmers USING btree (country_code);
CREATE INDEX ix_g2p_intake_form_farmers_foundational_id ON public.g2p_intake_form_farmers USING btree (foundational_id);
CREATE UNIQUE INDEX ix_g2p_intake_form_farmers_functional_record_id ON public.g2p_intake_form_farmers USING btree (functional_record_id);
CREATE INDEX ix_g2p_intake_form_farmers_geo_lowest_level_value_id ON public.g2p_intake_form_farmers USING btree (geo_lowest_level_value_id);
CREATE INDEX ix_g2p_intake_form_farmers_link_foundational_id ON public.g2p_intake_form_farmers USING btree (link_foundational_id);
CREATE INDEX ix_g2p_intake_form_farmers_link_internal_record_id ON public.g2p_intake_form_farmers USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_intake_form_farmers_plus_code ON public.g2p_intake_form_farmers USING btree (plus_code);
CREATE INDEX ix_g2p_intake_form_farmers_postal_code ON public.g2p_intake_form_farmers USING btree (postal_code);
CREATE UNIQUE INDEX ix_g2p_intake_form_submissions_application_reference ON public.g2p_intake_form_submissions USING btree (application_reference);
CREATE INDEX ix_g2p_intake_form_submissions_awe_request_id ON public.g2p_intake_form_submissions USING btree (awe_request_id);
CREATE INDEX ix_g2p_intake_form_submissions_deduplication_status_vs__2127 ON public.g2p_intake_form_submissions USING btree (deduplication_status_vs_intake_forms);
CREATE INDEX ix_g2p_intake_form_submissions_deduplication_status_vs_register ON public.g2p_intake_form_submissions USING btree (deduplication_status_vs_register);
CREATE INDEX ix_g2p_intake_form_submissions_form_id ON public.g2p_intake_form_submissions USING btree (form_id);
CREATE INDEX ix_g2p_intake_form_submissions_partner_id ON public.g2p_intake_form_submissions USING btree (partner_id);
CREATE INDEX ix_g2p_intake_form_submissions_register_id ON public.g2p_intake_form_submissions USING btree (register_id);
CREATE INDEX ix_g2p_intake_form_ui_tab_sections_section_id ON public.g2p_intake_form_ui_tab_sections USING btree (section_id);
CREATE INDEX ix_g2p_intake_form_ui_tab_sections_tab_id ON public.g2p_intake_form_ui_tab_sections USING btree (tab_id);
CREATE INDEX ix_g2p_intake_form_ui_tabs_form_id ON public.g2p_intake_form_ui_tabs USING btree (form_id);
CREATE UNIQUE INDEX ix_g2p_register_crops_functional_record_id ON public.g2p_register_crops USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_crops_link_foundational_id ON public.g2p_register_crops USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_crops_link_internal_record_id ON public.g2p_register_crops USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_definitions_master_register_id ON public.g2p_register_definitions USING btree (master_register_id);
CREATE INDEX ix_g2p_register_definitions_program_id ON public.g2p_register_definitions USING btree (program_id);
CREATE INDEX ix_g2p_register_definitions_program_mnemonic ON public.g2p_register_definitions USING btree (program_mnemonic);
CREATE UNIQUE INDEX ix_g2p_register_definitions_register_mnemonic ON public.g2p_register_definitions USING btree (register_mnemonic);
CREATE UNIQUE INDEX ix_g2p_register_farm_inputs_functional_record_id ON public.g2p_register_farm_inputs USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_farm_inputs_link_foundational_id ON public.g2p_register_farm_inputs USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_farm_inputs_link_internal_record_id ON public.g2p_register_farm_inputs USING btree (link_internal_record_id);
CREATE UNIQUE INDEX ix_g2p_register_farmer_phones_functional_record_id ON public.g2p_register_farmer_phones USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_farmer_phones_link_foundational_id ON public.g2p_register_farmer_phones USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_farmer_phones_link_internal_record_id ON public.g2p_register_farmer_phones USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_farmers_authentication_expiry_at ON public.g2p_register_farmers USING btree (authentication_expiry_at);
CREATE INDEX ix_g2p_register_farmers_country_code ON public.g2p_register_farmers USING btree (country_code);
CREATE INDEX ix_g2p_register_farmers_foundational_id ON public.g2p_register_farmers USING btree (foundational_id);
CREATE UNIQUE INDEX ix_g2p_register_farmers_functional_record_id ON public.g2p_register_farmers USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_farmers_geo_lowest_level_value_id ON public.g2p_register_farmers USING btree (geo_lowest_level_value_id);
CREATE INDEX ix_g2p_register_farmers_last_authentication_id ON public.g2p_register_farmers USING btree (last_authentication_id);
CREATE INDEX ix_g2p_register_farmers_link_foundational_id ON public.g2p_register_farmers USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_farmers_link_internal_record_id ON public.g2p_register_farmers USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_farmers_plus_code ON public.g2p_register_farmers USING btree (plus_code);
CREATE INDEX ix_g2p_register_farmers_postal_code ON public.g2p_register_farmers USING btree (postal_code);
CREATE INDEX ix_g2p_register_history_crops_functional_record_id ON public.g2p_register_history_crops USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_crops_internal_record_id ON public.g2p_register_history_crops USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_crops_link_foundational_id ON public.g2p_register_history_crops USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_crops_link_internal_record_id ON public.g2p_register_history_crops USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_crops_section_id ON public.g2p_register_history_crops USING btree (section_id);
CREATE INDEX ix_g2p_register_history_crops_subject_internal_record_id ON public.g2p_register_history_crops USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_crops_submission_id ON public.g2p_register_history_crops USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_crops_tab_id ON public.g2p_register_history_crops USING btree (tab_id);
CREATE INDEX ix_g2p_register_history_farm_inputs_functional_record_id ON public.g2p_register_history_farm_inputs USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_farm_inputs_internal_record_id ON public.g2p_register_history_farm_inputs USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_farm_inputs_link_foundational_id ON public.g2p_register_history_farm_inputs USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_farm_inputs_link_internal_record_id ON public.g2p_register_history_farm_inputs USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_farm_inputs_section_id ON public.g2p_register_history_farm_inputs USING btree (section_id);
CREATE INDEX ix_g2p_register_history_farm_inputs_subject_internal_record_id ON public.g2p_register_history_farm_inputs USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_farm_inputs_submission_id ON public.g2p_register_history_farm_inputs USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_farm_inputs_tab_id ON public.g2p_register_history_farm_inputs USING btree (tab_id);
CREATE INDEX ix_g2p_register_history_farmer_phones_functional_record_id ON public.g2p_register_history_farmer_phones USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_farmer_phones_internal_record_id ON public.g2p_register_history_farmer_phones USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_farmer_phones_link_foundational_id ON public.g2p_register_history_farmer_phones USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_farmer_phones_link_internal_record_id ON public.g2p_register_history_farmer_phones USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_farmer_phones_section_id ON public.g2p_register_history_farmer_phones USING btree (section_id);
CREATE INDEX ix_g2p_register_history_farmer_phones_subject_internal__e269 ON public.g2p_register_history_farmer_phones USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_farmer_phones_submission_id ON public.g2p_register_history_farmer_phones USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_farmer_phones_tab_id ON public.g2p_register_history_farmer_phones USING btree (tab_id);
CREATE INDEX ix_g2p_register_history_farmers_foundational_id ON public.g2p_register_history_farmers USING btree (foundational_id);
CREATE INDEX ix_g2p_register_history_farmers_functional_record_id ON public.g2p_register_history_farmers USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_farmers_internal_record_id ON public.g2p_register_history_farmers USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_farmers_link_foundational_id ON public.g2p_register_history_farmers USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_farmers_link_internal_record_id ON public.g2p_register_history_farmers USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_farmers_section_id ON public.g2p_register_history_farmers USING btree (section_id);
CREATE INDEX ix_g2p_register_history_farmers_subject_internal_record_id ON public.g2p_register_history_farmers USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_farmers_submission_id ON public.g2p_register_history_farmers USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_farmers_tab_id ON public.g2p_register_history_farmers USING btree (tab_id);
CREATE INDEX ix_g2p_register_history_household_members_foundational_id ON public.g2p_register_history_household_members USING btree (foundational_id);
CREATE INDEX ix_g2p_register_history_household_members_functional_record_id ON public.g2p_register_history_household_members USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_household_members_internal_record_id ON public.g2p_register_history_household_members USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_household_members_link_foundational_id ON public.g2p_register_history_household_members USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_household_members_link_internal_2a6c ON public.g2p_register_history_household_members USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_household_members_section_id ON public.g2p_register_history_household_members USING btree (section_id);
CREATE INDEX ix_g2p_register_history_household_members_subject_inter_6801 ON public.g2p_register_history_household_members USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_household_members_submission_id ON public.g2p_register_history_household_members USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_household_members_tab_id ON public.g2p_register_history_household_members USING btree (tab_id);
CREATE INDEX ix_g2p_register_history_households_functional_record_id ON public.g2p_register_history_households USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_households_internal_record_id ON public.g2p_register_history_households USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_households_link_foundational_id ON public.g2p_register_history_households USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_households_link_internal_record_id ON public.g2p_register_history_households USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_households_section_id ON public.g2p_register_history_households USING btree (section_id);
CREATE INDEX ix_g2p_register_history_households_subject_internal_record_id ON public.g2p_register_history_households USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_households_submission_id ON public.g2p_register_history_households USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_households_tab_id ON public.g2p_register_history_households USING btree (tab_id);
CREATE INDEX ix_g2p_register_history_lands_functional_record_id ON public.g2p_register_history_lands USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_lands_internal_record_id ON public.g2p_register_history_lands USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_lands_link_foundational_id ON public.g2p_register_history_lands USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_lands_link_internal_record_id ON public.g2p_register_history_lands USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_lands_section_id ON public.g2p_register_history_lands USING btree (section_id);
CREATE INDEX ix_g2p_register_history_lands_subject_internal_record_id ON public.g2p_register_history_lands USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_lands_submission_id ON public.g2p_register_history_lands USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_lands_tab_id ON public.g2p_register_history_lands USING btree (tab_id);
CREATE INDEX ix_g2p_register_history_livestocks_functional_record_id ON public.g2p_register_history_livestocks USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_livestocks_internal_record_id ON public.g2p_register_history_livestocks USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_livestocks_link_foundational_id ON public.g2p_register_history_livestocks USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_livestocks_link_internal_record_id ON public.g2p_register_history_livestocks USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_livestocks_section_id ON public.g2p_register_history_livestocks USING btree (section_id);
CREATE INDEX ix_g2p_register_history_livestocks_subject_internal_record_id ON public.g2p_register_history_livestocks USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_livestocks_submission_id ON public.g2p_register_history_livestocks USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_livestocks_tab_id ON public.g2p_register_history_livestocks USING btree (tab_id);
CREATE INDEX ix_g2p_register_history_membership_details_functional_record_id ON public.g2p_register_history_membership_details USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_history_membership_details_internal_record_id ON public.g2p_register_history_membership_details USING btree (internal_record_id);
CREATE INDEX ix_g2p_register_history_membership_details_link_foundational_id ON public.g2p_register_history_membership_details USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_history_membership_details_link_interna_72d8 ON public.g2p_register_history_membership_details USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_history_membership_details_section_id ON public.g2p_register_history_membership_details USING btree (section_id);
CREATE INDEX ix_g2p_register_history_membership_details_subject_inte_e400 ON public.g2p_register_history_membership_details USING btree (subject_internal_record_id);
CREATE INDEX ix_g2p_register_history_membership_details_submission_id ON public.g2p_register_history_membership_details USING btree (submission_id);
CREATE INDEX ix_g2p_register_history_membership_details_tab_id ON public.g2p_register_history_membership_details USING btree (tab_id);
CREATE INDEX ix_g2p_register_household_members_country_code ON public.g2p_register_household_members USING btree (country_code);
CREATE INDEX ix_g2p_register_household_members_foundational_id ON public.g2p_register_household_members USING btree (foundational_id);
CREATE UNIQUE INDEX ix_g2p_register_household_members_functional_record_id ON public.g2p_register_household_members USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_household_members_geo_lowest_level_value_id ON public.g2p_register_household_members USING btree (geo_lowest_level_value_id);
CREATE INDEX ix_g2p_register_household_members_link_foundational_id ON public.g2p_register_household_members USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_household_members_link_internal_record_id ON public.g2p_register_household_members USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_household_members_plus_code ON public.g2p_register_household_members USING btree (plus_code);
CREATE INDEX ix_g2p_register_household_members_postal_code ON public.g2p_register_household_members USING btree (postal_code);
CREATE INDEX ix_g2p_register_households_country_code ON public.g2p_register_households USING btree (country_code);
CREATE UNIQUE INDEX ix_g2p_register_households_functional_record_id ON public.g2p_register_households USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_households_geo_lowest_level_value_id ON public.g2p_register_households USING btree (geo_lowest_level_value_id);
CREATE INDEX ix_g2p_register_households_link_foundational_id ON public.g2p_register_households USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_households_link_internal_record_id ON public.g2p_register_households USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_households_plus_code ON public.g2p_register_households USING btree (plus_code);
CREATE INDEX ix_g2p_register_households_postal_code ON public.g2p_register_households USING btree (postal_code);
CREATE INDEX ix_g2p_register_lands_country_code ON public.g2p_register_lands USING btree (country_code);
CREATE UNIQUE INDEX ix_g2p_register_lands_functional_record_id ON public.g2p_register_lands USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_lands_geo_lowest_level_value_id ON public.g2p_register_lands USING btree (geo_lowest_level_value_id);
CREATE INDEX ix_g2p_register_lands_link_foundational_id ON public.g2p_register_lands USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_lands_link_internal_record_id ON public.g2p_register_lands USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_lands_plus_code ON public.g2p_register_lands USING btree (plus_code);
CREATE INDEX ix_g2p_register_lands_postal_code ON public.g2p_register_lands USING btree (postal_code);
CREATE UNIQUE INDEX ix_g2p_register_livestocks_functional_record_id ON public.g2p_register_livestocks USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_livestocks_link_foundational_id ON public.g2p_register_livestocks USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_livestocks_link_internal_record_id ON public.g2p_register_livestocks USING btree (link_internal_record_id);
CREATE UNIQUE INDEX ix_g2p_register_membership_details_functional_record_id ON public.g2p_register_membership_details USING btree (functional_record_id);
CREATE INDEX ix_g2p_register_membership_details_link_foundational_id ON public.g2p_register_membership_details USING btree (link_foundational_id);
CREATE INDEX ix_g2p_register_membership_details_link_internal_record_id ON public.g2p_register_membership_details USING btree (link_internal_record_id);
CREATE INDEX ix_g2p_register_sections_register_id ON public.g2p_register_sections USING btree (register_id);
CREATE INDEX ix_g2p_register_sections_section_id ON public.g2p_register_sections USING btree (section_id);
CREATE UNIQUE INDEX ix_g2p_register_sections_section_mnemonic ON public.g2p_register_sections USING btree (section_mnemonic);
CREATE INDEX ix_g2p_register_sections_section_register_id ON public.g2p_register_sections USING btree (section_register_id);
CREATE INDEX ix_g2p_registry_documents_bucket ON public.g2p_registry_documents USING btree (bucket);
CREATE UNIQUE INDEX ix_g2p_registry_documents_document_store_id ON public.g2p_registry_documents USING btree (document_store_id);
CREATE INDEX ix_incoming_classified_data_change_request_id ON public.incoming_classified_data USING btree (change_request_id);
CREATE INDEX ix_incoming_classified_data_data_model_id ON public.incoming_classified_data USING btree (data_model_id);
CREATE INDEX ix_incoming_classified_data_ingest_id ON public.incoming_classified_data USING btree (ingest_id);
CREATE INDEX ix_incoming_classified_data_ingestion_status ON public.incoming_classified_data USING btree (ingestion_status);
CREATE INDEX ix_incoming_classified_data_intake_form_id ON public.incoming_classified_data USING btree (intake_form_id);
CREATE INDEX ix_incoming_classified_data_intake_form_submission_id ON public.incoming_classified_data USING btree (intake_form_submission_id);
CREATE INDEX ix_incoming_classified_data_internal_record_id ON public.incoming_classified_data USING btree (internal_record_id);
CREATE INDEX ix_incoming_classified_data_partner_id ON public.incoming_classified_data USING btree (partner_id);
CREATE INDEX ix_incoming_classified_data_pipeline_action ON public.incoming_classified_data USING btree (pipeline_action);
CREATE INDEX ix_incoming_classified_data_register_id ON public.incoming_classified_data USING btree (register_id);
CREATE INDEX ix_incoming_classified_data_section_id ON public.incoming_classified_data USING btree (section_id);
CREATE INDEX ix_incoming_classified_data_semantic_pattern_id ON public.incoming_classified_data USING btree (semantic_pattern_id);
CREATE INDEX ix_incoming_classified_data_transformation_status ON public.incoming_classified_data USING btree (transformation_status);
CREATE INDEX ix_incoming_raw_data_classification_status ON public.incoming_raw_data USING btree (classification_status);
CREATE INDEX ix_incoming_raw_data_data_model_id ON public.incoming_raw_data USING btree (data_model_id);
CREATE INDEX ix_incoming_raw_data_ingest_correlation_id ON public.incoming_raw_data USING btree (ingest_correlation_id);
CREATE INDEX ix_incoming_raw_data_ingest_message_id ON public.incoming_raw_data USING btree (ingest_message_id);
CREATE INDEX ix_incoming_raw_data_partner_id ON public.incoming_raw_data USING btree (partner_id);
