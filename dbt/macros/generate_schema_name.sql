{#
  Every schema gets SCHEMA_PREFIX (empty in the real environment; tests set a unique one,
  so they never touch real data). A model with a custom schema (for example `silver`)
  lands in exactly that schema, not in `<target schema>_silver`.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ env_var('SCHEMA_PREFIX', '') }}{{ custom_schema_name if custom_schema_name is not none else target.schema }}
{%- endmacro %}
