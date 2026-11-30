import sqlite3
import runpy
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from fastapi.testclient import TestClient
from api import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_database(tmp_path, monkeypatch):
    project_dir = Path(__file__).resolve().parent

    monkeypatch.chdir(tmp_path)

    shutil.copy(
        project_dir / 'kyufukin_sample.csv',
        tmp_path / 'kyufukin_sample.csv'
    )

    for filename in (
        'create_errors_table.py',
        'import_csv.py',
        'insert_errors.py'
    ):
        runpy.run_path(str(project_dir / filename))


def test_home():
    response = client.get('/')

    assert response.status_code == 200
    assert response.json() == {
        'message': '給付金データ分析API'
    }


def test_summary():
    response = client.get('/summary')

    assert response.status_code == 200

    results = response.json()['summary']

    counts = {
        row[0]: row[1]
        for row in results
    }

    assert counts == {
        '支払済': 79,
        '審査中': 11,
        '不支払': 10
    }


def test_claims():
    response = client.get(
        '/claims',
        params={'status': '支払済', 'min_amount': 100000}
    )

    assert response.status_code == 200

    claims = response.json()['claims']

    assert len(claims) > 0

    for claim in claims:
        assert claim['status'] == '支払済'
        assert claim['claim_amount'] >= 100000


def test_invalid_amount():
    response = client.get(
        '/claims',
        params={'status': '支払済', 'min_amount': -10000}
    )

    assert response.status_code == 422


def test_invalid_status():
    response = client.get(
        '/claims',
        params={'status': '確認中', 'min_amount': 0}
    )

    assert response.status_code == 422


def test_statistics():
    response = client.get('/statistics')

    assert response.status_code == 200

    data = response.json()

    assert data['total_claims'] == 100
    assert data['average_amount'] == 92900
    assert data['max_amount'] == 750000
    assert data['min_amount'] == 5000
    assert data['paid_rate'] == pytest.approx(0.79)


def test_statistics_db_error():
    with patch(
        'api.sqlite3.connect',
        side_effect=sqlite3.OperationalError('接続失敗')
    ):
        response = client.get('/statistics')

    assert response.status_code == 500
    assert response.json()['detail'] == 'データベース集計エラー'


def test_summary_db_error():
    with patch(
        'api.sqlite3.connect',
        side_effect=sqlite3.OperationalError('接続失敗')
    ):
        response = client.get('/summary')

    assert response.status_code == 500
    assert response.json()['detail'] == 'データベース集計エラー'


def test_claims_db_error():
    with patch(
        'api.sqlite3.connect',
        side_effect=sqlite3.OperationalError('接続失敗')
    ):
        response = client.get(
            '/claims',
            params={'status': '支払済', 'min_amount': 0}
        )

    assert response.status_code == 500
    assert response.json()['detail'] == 'データベース接続エラー'


def test_errors():
    response = client.get(
        '/errors',
        params={'claim_type': '入院給付金'}
    )

    assert response.status_code == 200

    errors = response.json()['errors']

    assert len(errors) == 4

    for error in errors:
        assert error['claim_type'] == '入院給付金'


def test_errors_keyword():
    response = client.get(
        '/errors',
        params={'keyword': '日数'}
    )

    assert response.status_code == 200

    errors = response.json()['errors']

    assert len(errors) == 3

    assert {error['claim_id'] for error in errors} == {
        'A007', 'A068', 'A019'
    }


def test_errors_correct_action():
    response = client.get(
        '/errors',
        params={'keyword': '必要項目'}
    )

    assert response.status_code == 200

    errors = response.json()['errors']

    assert len(errors) == 1
    assert errors[0]['claim_id'] == 'A089'
    assert '必要項目' in errors[0]['correct_action']


def test_errors_combined():
    response = client.get(
        '/errors',
        params={
            'claim_type': '入院給付金',
            'keyword': '日数'
        }
    )

    assert response.status_code == 200

    errors = response.json()['errors']

    assert len(errors) == 2

    assert {error['claim_id'] for error in errors} == {
        'A007', 'A068'
    }


def test_errors_all():
    response = client.get('/errors')

    assert response.status_code == 200
    assert len(response.json()['errors']) == 13


def test_errors_no_results():
    response = client.get(
        '/errors',
        params={'keyword': 'テスト該当なし'}
    )

    assert response.status_code == 200
    assert response.json() == {'errors': []}


@pytest.mark.parametrize(
    'params',
    [
        {'keyword': ''},
        {'claim_type': ''}
    ]
)
def test_errors_empty_input(params):
    response = client.get(
        '/errors',
        params=params
    )

    assert response.status_code == 422


def test_errors_db_error():
    with patch(
        'api.sqlite3.connect',
        side_effect=sqlite3.OperationalError('接続失敗')
    ):
        response = client.get(
            '/errors',
            params={'claim_type': '入院給付金'}
        )

    assert response.status_code == 500
    assert response.json()['detail'] == '査定誤り事例の検索エラー'


def test_create_error():
    with patch('api.sqlite3.connect') as mock_connect:
        conn = mock_connect.return_value
        cursor = conn.cursor.return_value
        cursor.fetchone.return_value = ('A003',)

        response = client.post(
            '/errors',
            json={
                'claim_id': 'A003',
                'claim_type': '入院給付金',
                'error_detail': '入院日数の計算誤り',
                'correct_action': '診断書を再確認する'
            }
        )

        assert response.status_code == 201
        conn.commit.assert_called_once()


def test_create_error_not_found():
    with patch('api.sqlite3.connect') as mock_connect:
        conn = mock_connect.return_value
        cursor = conn.cursor.return_value
        cursor.fetchone.return_value = None

        response = client.post(
            '/errors',
            json={
                'claim_id': 'A999',
                'claim_type': '入院給付金',
                'error_detail': '入院日数の計算誤り',
                'correct_action': '診断書を再確認する'
            }
        )

        assert response.status_code == 404
        assert response.json()['detail'] == '案件番号が存在しません'
        conn.commit.assert_not_called()


def test_create_error_invalid_input():
    response = client.post(
        '/errors',
        json={
            'claim_id': 'A003',
            'claim_type': '入院給付金',
            'error_detail': '入院日数の計算誤り'
        }
    )

    assert response.status_code == 422


def test_create_error_db_error():
    with patch(
        'api.sqlite3.connect',
        side_effect=sqlite3.OperationalError('接続失敗')
    ):
        response = client.post(
            '/errors',
            json={
                'claim_id': 'A003',
                'claim_type': '入院給付金',
                'error_detail': '入院日数の計算誤り',
                'correct_action': '診断書を再確認する'
            }
        )

    assert response.status_code == 500
    assert response.json()['detail'] == '査定誤りの事例の登録エラー'


def test_error_details():
    response = client.get('/errors/details')

    assert response.status_code == 200

    details = response.json()['details']

    assert len(details) == 13

    for detail in details:
        assert 'claim_id' in detail
        assert 'claim_amount' in detail
        assert 'status' in detail
        assert 'claim_type' in detail
        assert 'error_detail' in detail
        assert 'correct_action' in detail

    a028_details = [
        detail for detail in details
        if detail['claim_id'] == 'A028'
    ]

    assert len(a028_details) == 2

    assert {
        detail['claim_type']
        for detail in a028_details
    } == {
        '入院給付金',
        '通院給付金'
    }

    for detail in a028_details:
        assert detail['claim_amount'] == 270000
        assert detail['status'] == '支払済'


def test_error_details_db_error():
    with patch(
        'api.sqlite3.connect',
        side_effect=sqlite3.OperationalError('接続失敗')
    ):
        response = client.get('/errors/details')

    assert response.status_code == 500
    assert response.json()['detail'] == '査定誤り詳細情報の取得エラー'


def test_create_error_integration():
    new_error = {
        'claim_id': 'A003',
        'claim_type': '入院給付金',
        'error_detail': '入院期間の確認漏れ',
        'correct_action': '診断書と請求内容を照合する'
    }

    response = client.post('/errors', json=new_error)

    assert response.status_code == 201

    response = client.get('/errors')

    assert response.status_code == 200

    errors = response.json()['errors']

    assert len(errors) == 14
    assert new_error in errors

    conn = sqlite3.connect('kyufukin.db')

    try:
        count = conn.execute('''
            SELECT COUNT(*)
            FROM assessment_errors
            WHERE claim_id = ?
        ''', ('A003',)).fetchone()[0]

        assert count == 1

    finally:
        conn.close()
