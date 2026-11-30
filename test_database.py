import sqlite3
import runpy
import shutil
from pathlib import Path

import pytest


def test_foreign_key(tmp_path, monkeypatch):
    project_dir = Path(__file__).resolve().parent

    monkeypatch.chdir(tmp_path)

    runpy.run_path(str(
        project_dir / 'create_errors_table.py'
    ))

    conn = sqlite3.connect('kyufukin.db')
    conn.execute('PRAGMA foreign_keys = ON')

    try:
        with pytest.raises(sqlite3.IntegrityError, match='FOREIGN KEY'):
            conn.execute('''
                INSERT INTO assessment_errors
                (claim_id, claim_type, error_detail, correct_action)
                VALUES (?, ?, ?, ?)
            ''', (
                'A999',
                '入院給付金',
                'テスト用の誤り',
                'テスト用の対応'
            ))

    finally:
        conn.rollback()
        conn.close()


def test_upsert(tmp_path, monkeypatch):
    project_dir = Path(__file__).resolve().parent

    monkeypatch.chdir(tmp_path)

    shutil.copy(
        project_dir / 'kyufukin_sample.csv',
        tmp_path / 'kyufukin_sample.csv'
    )

    runpy.run_path(str(
        project_dir / 'create_errors_table.py'
    ))

    runpy.run_path(str(
        project_dir / 'import_csv.py'
    ))

    conn = sqlite3.connect('kyufukin.db')

    try:
        conn.execute('''
            UPDATE claims
            SET claim_amount = 1
            WHERE claim_id = 'A001'
        ''')
        conn.commit()

        runpy.run_path(str(
            project_dir / 'import_csv.py'
        ))

        count = conn.execute(
            'SELECT COUNT(*) FROM claims'
        ).fetchone()[0]

        amount = conn.execute('''
            SELECT claim_amount FROM claims
            WHERE claim_id = 'A001'
        ''').fetchone()[0]

        assert count == 100
        assert amount == 56000

    finally:
        conn.close()


def test_sample_errors(tmp_path, monkeypatch):
    project_dir = Path(__file__).resolve().parent

    monkeypatch.chdir(tmp_path)

    shutil.copy(
        project_dir / 'kyufukin_sample.csv',
        tmp_path / 'kyufukin_sample.csv'
    )

    runpy.run_path(str(
        project_dir / 'create_errors_table.py'
    ))

    runpy.run_path(str(
        project_dir / 'import_csv.py'
    ))

    runpy.run_path(str(
        project_dir / 'insert_errors.py'
    ))

    conn = sqlite3.connect('kyufukin.db')

    try:
        count = conn.execute(
            'SELECT COUNT(*) FROM assessment_errors'
        ).fetchone()[0]

        assert count == 13

        results = conn.execute('''
            SELECT claim_type, COUNT(*)
            FROM assessment_errors
            GROUP BY claim_type
        ''').fetchall()

        assert dict(results) == {
            '入院給付金': 4,
            '手術給付金': 4,
            '通院給付金': 3,
            '診断給付金': 2
        }

        results = conn.execute('''
            SELECT claim_type
            FROM assessment_errors
            WHERE claim_id = 'A028'
        ''').fetchall()

        assert set(results) == {
            ('入院給付金',),
            ('通院給付金',)
        }

    finally:
        conn.close()


def test_duplicate_sample_errors(tmp_path, monkeypatch):
    project_dir = Path(__file__).resolve().parent

    monkeypatch.chdir(tmp_path)

    shutil.copy(
        project_dir / 'kyufukin_sample.csv',
        tmp_path / 'kyufukin_sample.csv'
    )

    runpy.run_path(str(
        project_dir / 'create_errors_table.py'
    ))

    runpy.run_path(str(
        project_dir / 'import_csv.py'
    ))

    for _ in range(2):
        runpy.run_path(str(
            project_dir / 'insert_errors.py'
        ))

    conn = sqlite3.connect('kyufukin.db')

    try:
        count = conn.execute(
            'SELECT COUNT(*) FROM assessment_errors'
        ).fetchone()[0]

        assert count == 13

    finally:
        conn.close()


@pytest.mark.parametrize(
    'csv_data, expected_message',
    [
        (
            'claim_id,claim_amount,status\nB001,56000,支払済\n',
            '案件番号の形式が不正です'
        ),
        (
            'claim_id,claim_amount,status\n'
            'A001,56000,支払済\n'
            'A001,40000,審査中\n',
            '案件番号が重複しています'
        ),
        (
            'claim_id,claim_amount,status\nA001,abc,支払済\n',
            '請求金額は整数で入力してください'
        ),
        (
            'claim_id,claim_amount,status\nA001,-5000,支払済\n',
            '請求金額に負の値は指定できません'
        ),
        (
            'claim_id,claim_amount,status\nA001,56000,確認中\n',
            '支払状況が不正です'
        ),
        (
            'claim_id,claim_amount\nA001,56000\n',
            'CSVに必要なカラムがありません'
        )
    ],
    ids=[
        'invalid_claim_id',
        'duplicate_claim_id',
        'invalid_amount',
        'negative_amount',
        'invalid_status',
        'missing_column'
    ]
)
def test_invalid_csv(
    tmp_path, monkeypatch, csv_data, expected_message
):
    project_dir = Path(__file__).resolve().parent

    monkeypatch.chdir(tmp_path)

    (tmp_path / 'kyufukin_sample.csv').write_text(
        csv_data,
        encoding='utf-8'
    )

    runpy.run_path(str(
        project_dir / 'create_errors_table.py'
    ))

    with pytest.raises(ValueError, match=expected_message):
        runpy.run_path(str(
            project_dir / 'import_csv.py'
        ))

    conn = sqlite3.connect('kyufukin.db')

    try:
        count = conn.execute(
            'SELECT COUNT(*) FROM claims'
        ).fetchone()[0]

        assert count == 0

    finally:
        conn.close()


def test_csv_rollback(tmp_path, monkeypatch):
    project_dir = Path(__file__).resolve().parent

    monkeypatch.chdir(tmp_path)

    runpy.run_path(str(
        project_dir / 'create_errors_table.py'
    ))

    conn = sqlite3.connect('kyufukin.db')

    try:
        conn.execute('''
            INSERT INTO claims
            (claim_id, claim_amount, status)
            VALUES (?, ?, ?)
        ''', ('A001', 56000, '審査中'))

        conn.commit()

        (tmp_path / 'kyufukin_sample.csv').write_text(
            'claim_id,claim_amount,status\n'
            'A001,100000,支払済\n'
            'A002,40000,支払済\n'
            'A003,-5000,支払済\n',
            encoding='utf-8'
        )

        with pytest.raises(ValueError, match='負の値'):
            runpy.run_path(str(
                project_dir / 'import_csv.py'
            ))

        results = conn.execute('''
            SELECT claim_id, claim_amount, status
            FROM claims
        ''').fetchall()

        assert results == [
            ('A001', 56000, '審査中')
        ]

    finally:
        conn.close()
