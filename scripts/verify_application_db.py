#!/usr/bin/env python3
"""Verify migrated demo invariants; --baseline is for pre-user-import evidence."""
import argparse
import json
from pathlib import Path
from mysql_client import build_command, query_rows
from verify_manifest_sql import check_counts

ROOT = Path(__file__).resolve().parents[1]


def verify(command, baseline=False):
    manifest = json.loads((ROOT / 'db/demo/synthetic_demo.json').read_text())
    version = query_rows(command, 'SELECT VERSION(), @@sql_mode, @@foreign_key_checks;')[0]
    print('Server:', version[0], 'SQL mode:', version[1])
    assert version[2] == '1', 'Foreign key checks disabled'
    assert 'ONLY_FULL_GROUP_BY' in version[1] and 'STRICT_TRANS_TABLES' in version[1]
    marker = query_rows(command, 'SELECT seed_hash, revision FROM Dataset_Version WHERE version_id = 1;')
    assert marker and marker[0][0] == manifest['sql_sha256'], 'Wrong dataset marker'
    checks = {
        'synthetic structures': "SELECT COUNT(*) FROM Structure WHERE source_database <> 'SYNTHETIC' OR cif_path IS NOT NULL",
        'composition links': 'SELECT COUNT(*) FROM Structure s LEFT JOIN Composition c ON c.composition_id=s.composition_id WHERE c.composition_id IS NULL OR c.canonical_formula<>s.canonical_formula',
        'synthetic measurements': "SELECT COUNT(*) FROM Measurement WHERE synthetic <> 1 OR JSON_UNQUOTE(JSON_EXTRACT(raw_properties,'$.synthetic')) <> 'true'",
        'fictional citations': "SELECT COUNT(*) FROM Publication WHERE doi NOT LIKE 'synthetic:%'",
        'grade/reason': "SELECT COUNT(*) FROM Measurement WHERE (grade='Not usable' AND not_usable_reason_code IS NULL) OR ((grade IS NULL OR grade<>'Not usable') AND not_usable_reason_code IS NOT NULL)",
        'benchmark visibility': "SELECT COUNT(*) FROM benchmark_magnetic_properties WHERE review_status<>'approved' OR grade NOT IN ('A','B')",
        'usable visibility': "SELECT COUNT(*) FROM usable_magnetic_properties WHERE review_status<>'approved' OR grade NOT IN ('A','B','C')",
        'K1 units': "SELECT COUNT(*) FROM Measurement WHERE normalized_properties IS NOT NULL AND ABS(CAST(JSON_UNQUOTE(JSON_EXTRACT(normalized_properties,'$.k1_J_m3')) AS DOUBLE)-1000000*CAST(JSON_UNQUOTE(JSON_EXTRACT(raw_properties,'$.k1.value')) AS DOUBLE))>0.00001",
        'typed normalization': "SELECT COUNT(*) FROM Normalized_Property n JOIN Measurement m ON m.measurement_id=n.measurement_id WHERE JSON_EXTRACT(m.normalized_properties,CONCAT('$.',n.property_name)) IS NULL OR ABS(n.value-CAST(JSON_UNQUOTE(JSON_EXTRACT(m.normalized_properties,CONCAT('$.',n.property_name))) AS DOUBLE))>GREATEST(ABS(n.value)*1e-12,1e-30)",
    }
    for label, sql in checks.items():
        assert query_rows(command, sql + ';')[0][0] == '0', label
        print('PASS:', label)
    if baseline:
        assert not check_counts(command, manifest['table_counts']), 'Base counts differ'
        expected = {'Composition': 102, 'Reason_Code': 11, 'Normalized_Property': 17610,
                    'schema_migrations': 10, 'benchmark_magnetic_properties': 1550,
                    'usable_magnetic_properties': 3874}
        assert not check_counts(command, expected), 'Application counts differ'
        grades = dict((g, int(n)) for g, n in query_rows(command, 'SELECT grade,COUNT(*) FROM Measurement GROUP BY grade;'))
        assert grades == manifest['grade_counts'], 'Grade counts differ'
    return version[0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name, default in (('mysql','mysql'), ('database','rareeart_demo'), ('host',None), ('port',None), ('user',None), ('socket',None)):
        p.add_argument('--'+name, default=default)
    p.add_argument('--baseline', action='store_true')
    a = p.parse_args()
    verify(build_command(a.mysql,a.database,a.host,a.port,a.user,a.socket), a.baseline)
    print('Application database verification passed.')


if __name__ == '__main__':
    main()
