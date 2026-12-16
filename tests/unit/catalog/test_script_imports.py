def test_catalog_scripts_import() -> None:
    import scripts.build_index
    import scripts.ingest_roster

    assert callable(scripts.build_index.main)
    assert callable(scripts.ingest_roster.main)
