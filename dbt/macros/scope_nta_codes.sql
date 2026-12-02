{#
  The project scope (ADR 0009): the 2020 NTA codes in SCOPE_NTA_CODES, comma-separated.
  The pipeline sets it from Settings; when running dbt by hand, load .env first.
#}
{% macro scope_nta_codes() -%}
    {%- set codes = [] -%}
    {%- for code in env_var('SCOPE_NTA_CODES').split(',') -%}
        {%- if code.strip() -%}{%- do codes.append(code.strip()) -%}{%- endif -%}
    {%- endfor -%}
    {{ return(codes) }}
{%- endmacro %}

{% macro scope_nta_codes_sql() -%}
    {%- for code in scope_nta_codes() -%}
        '{{ code }}'{{ ", " if not loop.last }}
    {%- endfor -%}
{%- endmacro %}
