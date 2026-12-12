# garden init: guided setup for a new gardener
Labels: cli, onboarding

Questions: plan year; postal code (zone, frost dates, latitude, each overridable); containers/ground/both; bag sizes; perennials; seed vs starts; units; currency; market region. Writes `data/local/garden.toml`, builds the DB, loads shipped reference data, adds no plantings. Depends on #003 and the planting templates (#004). `--non-interactive` and `--from-ods` supported.
