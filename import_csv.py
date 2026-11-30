import csv
import re
import sqlite3

conn = None

try:
    conn = sqlite3.connect('kyufukin.db')
    conn.execute('PRAGMA foreign_keys = ON')
    cursor = conn.cursor()

    with open('kyufukin_sample.csv', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)

        required_columns = {
            'claim_id',
            'claim_amount',
            'status'
        }

        if not required_columns.issubset(reader.fieldnames or []):
            raise ValueError('CSVに必要なカラムがありません')

        seen_ids = set()

        for line_number, row in enumerate(reader, start=2):

            claim_id = (row['claim_id'] or '').strip()
            amount = (row['claim_amount'] or '').strip()
            status = (row['status'] or '').strip()

            if not re.fullmatch(r'A[0-9]{3}', claim_id):
                raise ValueError(
                    f'{line_number}行目：案件番号の形式が不正です'
                )

            if claim_id in seen_ids:
                raise ValueError(
                    f'{line_number}行目：案件番号が重複しています'
                )

            seen_ids.add(claim_id)

            try:
                claim_amount = int(amount)
            except ValueError:
                raise ValueError(
                    f'{line_number}行目：請求金額は整数で入力してください'
                )

            if claim_amount < 0:
                raise ValueError(
                    f'{line_number}行目：請求金額に負の値は指定できません'
                )

            if status not in ('支払済', '審査中', '不支払'):
                raise ValueError(
                    f'{line_number}行目：支払状況が不正です'
                )

            cursor.execute('''
                INSERT INTO claims
                (claim_id, claim_amount, status)
                VALUES (?, ?, ?)
                ON CONFLICT(claim_id) DO UPDATE SET
                    claim_amount = excluded.claim_amount,
                    status = excluded.status
            ''', (
                claim_id,
                claim_amount,
                status
            ))

    conn.commit()

    print('CSVデータを登録・更新しました')

except (sqlite3.Error, OSError, ValueError, KeyError, csv.Error) as e:
    if conn is not None:
        conn.rollback()

    print('CSVデータの登録・更新エラー:', e)
    raise

finally:
    if conn is not None:
        conn.close()
