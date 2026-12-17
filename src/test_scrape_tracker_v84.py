import copy
import csv
import json
import io
from contextlib import redirect_stdout
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scrape_tracker as s


def sample():
    return {
        'id': 173747, 'name': 'A. v. Noem', 'court': 'D. Mass.',
        'dockets': [{'number': '25-1234', 'url': '', 'role': 'appeal'},
                    {'number': '3:26-cv-30031', 'url': 'https://example.test/docket/1/', 'role': 'primary'}],
        'filings': [{'label': 'Complaint', 'date': ''}, {'label': 'Amended Complaint', 'date': '2026-03-16'}],
        'filed': '2026-02-27', 'state_ag': ['State Amicus Brief for Defendants', 'State Amicus Brief for Plaintiffs'],
        'status': 'Decision Pending', 'issue': 'Immigration and Citizenship',
        'group': 'neutral',
        'topic': 'Immigration Detention Policy', 'last': '2026-03-16',
    }


class MigrationTests(unittest.TestCase):
    def test_transform(self):
        row = s.transform_case(sample())
        self.assertEqual(list(row), s.CASES_CSV_COLS)
        self.assertEqual(row['case_name'], 'A. v. Noem (D. Mass.)\n\n3:26-cv-30031')
        self.assertEqual(row['case_url'], 'https://example.test/docket/1/')
        self.assertEqual(row['filings'], 'Complaint\n\nAmended Complaint\n\n2026-03-16')
        self.assertEqual(row['state_ags'], 'Plaintiff-side\u00a0State\u00a0Amicus, Defendant-side\u00a0State\u00a0Amicus')
        self.assertEqual(row['outcome_group'],'neutral')

    def test_clean_courtlistener_urls(self):
        expected = 'https://www.courtlistener.com/docket/73562893/brennan-v-blanche/'
        for value in (
            expected,
            'http://courtlistener.com/docket/73562893/brennan-v-blanche/',
            expected + '?order_by=desc&#038;utm_source=test/',
            expected + '&#038;sa=D&#038;source=docs/',
            'https://www.google.com/url?q=' + expected + '&sa=D&source=docs',
        ):
            self.assertEqual(s.clean_case_url(value), expected)
        case = sample()
        case['dockets'][1]['url'] = expected + '&#038;sa=D/'
        self.assertEqual(s.transform_case(case)['case_url'], expected)

    def test_unrelated_urls_not_rewritten(self):
        for value in ('', 'https://storage.courtlistener.com/recap/file/',
                      'https://example.test/docket/123/?keep=true',
                      'https://www.google.com/url?q=https://example.test/docket/123/',
                      'https://courtlistener.com.evil.test/docket/123/slug/'):
            self.assertEqual(s.clean_case_url(value), value)

    def test_regression_matches_canonical_docket(self):
        case = sample()
        case['dockets'][1]['url'] = 'https://www.courtlistener.com/docket/123/current-slug/'
        row = s.transform_case(case)
        old = dict(row, case_url='http://courtlistener.com/docket/123/old-slug/?utm_source=test')
        out = io.StringIO()
        with redirect_stdout(out):
            s.regression_report([old], [case], [row])
        self.assertIn('matched=1; unmatched=0', out.getvalue())

    def test_shared_docket_urls_remain_ambiguous(self):
        first = sample()
        second = copy.deepcopy(first)
        second['id'] += 1
        second['dockets'][1]['number'] = '3:26-cv-30032'
        for case in (first, second):
            case['dockets'][1]['url'] = 'https://www.courtlistener.com/docket/123/shared/'
        rows = [s.transform_case(c) for c in (first, second)]
        out = io.StringIO()
        with redirect_stdout(out):
            s.regression_report([rows[0]], [first, second], rows)
        self.assertIn('matched=0; unmatched=1', out.getvalue())
        self.assertNotIn('\r', out.getvalue())

    def test_distinct_old_urls_to_same_source_remain_ambiguous(self):
        case = sample()
        case['dockets'][0]['url'] = 'https://www.courtlistener.com/docket/124/appeal/'
        case['dockets'][1]['url'] = 'https://www.courtlistener.com/docket/123/primary/'
        row = s.transform_case(case)
        other = dict(row, case_url=case['dockets'][0]['url'])
        out = io.StringIO()
        with redirect_stdout(out):
            s.regression_report([row, other], [case], [row])
        self.assertIn('matched=0; unmatched=2', out.getvalue())

    def test_aliases(self):
        for short, full in s.TOPIC_ALIASES.items():
            case = sample(); case['topic'] = short
            self.assertEqual(s.transform_case(case)['executive_action'], full)
            self.assertTrue(full.startswith(short[:-1]))

    def test_optional_fields(self):
        case = sample(); case.update(court='', dockets=[], filings=[], state_ag=[])
        row = s.transform_case(case)
        self.assertEqual(row['case_name'], 'A. v. Noem')
        for key in ('case_url', 'filings', 'state_ags'):
            self.assertEqual(row[key], '')

    def test_primary_without_url_not_replaced_by_appeal(self):
        case = sample(); case['dockets'][0]['url'] = 'https://example.test/appeal'; case['dockets'][1]['url'] = ''
        self.assertEqual(s.transform_case(case)['case_url'], '')

    def test_count_and_duplicate_ids(self):
        case = sample()
        self.assertEqual(s.validate_source({'cases': [case], 'totals': {'total': 1}}), [case])
        for cases, total in [([case], 2), ([case, copy.deepcopy(case)], 2), ([], 0)]:
            with self.assertRaises(ValueError):
                s.validate_source({'cases': cases, 'totals': {'total': total}})

    def test_invalid_schema_values(self):
        for key, value in [('state_ag', ['Unexpected']), ('filed', '02-27-2026'), ('topic', ''), ('filings', None)]:
            case = sample(); case[key] = value
            with self.assertRaises(ValueError):
                s.transform_case(case)

    def test_output_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp); rows = [s.transform_case(sample())]
            s.write_outputs(rows, out)
            self.assertTrue((out / 'cases.csv').read_bytes().startswith(b'\xef\xbb\xbf'))
            self.assertEqual(s.read_baseline(out / 'cases.csv'), rows)
            self.assertEqual(set(json.loads((out / 'filters.json').read_text(encoding='utf-8'))),
                             {'State AGs', 'Case Status', 'Issue', 'Executive Action'})
            self.assertRegex((out / 'last_run.txt').read_text(), r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')

    def test_replace_failure_rolls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp); original = [s.transform_case(sample())]
            s.write_outputs(original, out)
            before = {n: (out/n).read_bytes() for n in s.FILES}
            changed = [dict(original[0], case_status='Changed')]
            real_replace = s.os.replace
            def fail_second(src, dst):
                if Path(dst).name == 'filters.json':
                    raise PermissionError('simulated locked file')
                return real_replace(src, dst)
            with patch.object(s.os, 'replace', side_effect=fail_second):
                with self.assertRaises(PermissionError):
                    s.write_outputs(changed, out)
            self.assertEqual(before, {n: (out/n).read_bytes() for n in s.FILES})

    def test_count_decrease_blocks_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp); row = s.transform_case(sample())
            s.write_outputs([row, dict(row, case_name='Second')], out)
            before = {n: (out/n).read_bytes() for n in s.FILES}
            with patch.object(s, 'fetch_source', return_value={'cases': [sample()], 'totals': {'total': 1}}), \
                 patch('sys.argv', ['scrape_tracker.py', '--output-dir', str(out)]):
                with self.assertRaises(RuntimeError):
                    s.main()
            self.assertEqual(before, {n: (out/n).read_bytes() for n in s.FILES})

    def test_outcome_group_preserved(self):
        for group in s.OUTCOME_GROUPS:
            with self.subTest(group=group):
                case = sample()
                case['group'] = group
                row = s.transform_case(case)
                self.assertEqual(row['outcome_group'], group)

    def test_missing_or_invalid_outcome_group(self):
        case = sample()
        del case['group']

        with self.assertRaises(KeyError):
            s.transform_case(case)

        for value in ('unknown', '', None):
            with self.subTest(value=value):
                case = sample()
                case['group'] = value

                with self.assertRaises(ValueError):
                    s.transform_case(case)

    def test_outcome_reconciliation(self):
        rows = [
            dict(s.transform_case(sample()), outcome_group='plaintiff'),
            dict(s.transform_case(sample()), outcome_group='government'),
            dict(s.transform_case(sample()), outcome_group='neutral'),
        ]

        totals = {
            'groups': {
                'plaintiff': 1,
                'government': 1,
                'neutral': 1,
            }
        }

        self.assertEqual(
            s.validate_outcome_groups(rows, totals),
            totals['groups']
        )

        # Zero-count groups must also reconcile.
        totals = {
            'groups': {
                'plaintiff': 0,
                'government': 0,
                'neutral': 1,
            }
        }

        self.assertEqual(
            s.validate_outcome_groups([rows[2]], totals),
            totals['groups']
        )

    def test_invalid_outcome_totals(self):
        rows = [s.transform_case(sample())]

        invalid_totals = [
            {'plaintiff': 1, 'government': 0, 'neutral': 0},
            {'plaintiff': 0, 'government': 0, 'neutral': 2},
            {'plaintiff': 0, 'government': 0},
            {'plaintiff': -1, 'government': 0, 'neutral': 2},
            {'plaintiff': 0, 'government': 0, 'neutral': '1'},
            {'plaintiff': 0, 'government': 0, 'neutral': True},
            {'plaintiff': 0, 'government': 0, 'neutral': 1,
             'unknown': 0},
        ]

        for groups in invalid_totals:
            with self.subTest(groups=groups):
                with self.assertRaises(ValueError):
                    s.validate_outcome_groups(
                        rows, {'groups': groups}
                    )

    def test_legacy_baseline_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cases.csv'
            case = sample()
            row = s.transform_case(case)

            legacy = {
                col: row[col]
                for col in s.LEGACY_CSV_COLS
            }

            with path.open(
                'w', encoding='utf-8-sig', newline=''
            ) as f:
                writer = csv.DictWriter(
                    f, fieldnames=s.LEGACY_CSV_COLS
                )
                writer.writeheader()
                writer.writerow(legacy)

            self.assertEqual(
                s.read_baseline(path, allow_legacy=True),
                [legacy]
            )

            # New output validation must remain strict.
            with self.assertRaises(ValueError):
                s.read_baseline(path)

            # Regression must support a nine-column baseline.
            out = io.StringIO()

            with redirect_stdout(out):
                s.regression_report([legacy], [case], [row])

            self.assertIn(
                'matched=1; unmatched=0',
                out.getvalue()
            )

    def test_regression_reports_outcome_change(self):
        case = sample()
        row = s.transform_case(case)
        old = dict(row, outcome_group='plaintiff')

        out = io.StringIO()

        with redirect_stdout(out):
            s.regression_report([old], [case], [row])

        self.assertIn(
            "'outcome_group': 1",
            out.getvalue()
        )

    def test_outcome_mismatch_blocks_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            row = s.transform_case(sample())

            s.write_outputs([row], out)

            before = {
                n: (out / n).read_bytes()
                for n in s.FILES
            }

            source = {
                'cases': [sample()],
                'totals': {
                    'total': 1,
                    'groups': {
                        'plaintiff': 1,
                        'government': 0,
                        'neutral': 0,
                    }
                }
            }

            with patch.object(s, 'fetch_source', return_value=source), \
                 patch('sys.argv', [
                     'scrape_tracker.py',
                     '--output-dir', str(out)
                 ]):
                with self.assertRaisesRegex(
                    ValueError, 'Outcome reconciliation failed'
                ):
                    s.main()

            self.assertEqual(
                before,
                {
                    n: (out / n).read_bytes()
                    for n in s.FILES
                }
            )

if __name__ == '__main__':
    unittest.main()