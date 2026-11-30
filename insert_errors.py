import sqlite3

sample_errors = [
    (
        'A007',
        '入院給付金',
        '入院日数の計算誤り',
        '支払対象日数を再確認する'
    ),
    (
        'A028',
        '入院給付金',
        '入院開始日の確認漏れ',
        '診断書に記載された入院開始日を確認する'
    ),
    (
        'A068',
        '入院給付金',
        '支払対象日数の確認漏れ',
        '診断書と入院期間を照合する'
    ),
    (
        'A083',
        '入院給付金',
        '退院日の確認誤り',
        '診断書に記載された退院日を再確認する'
    ),
    (
        'A014',
        '手術給付金',
        '手術名称の確認誤り',
        '診断書と手術名称を照合する'
    ),
    (
        'A037',
        '手術給付金',
        '手術実施日の確認漏れ',
        '手術実施日を再確認する'
    ),
    (
        'A062',
        '手術給付金',
        '支払対象条件の確認漏れ',
        '契約内容と支払対象条件を照合する'
    ),
    (
        'A095',
        '手術給付金',
        '手術回数の確認誤り',
        '手術の実施記録と請求内容を照合する'
    ),
    (
        'A019',
        '通院給付金',
        '通院日数の計算誤り',
        '通院記録と対象日数を再確認する'
    ),
    (
        'A028',
        '通院給付金',
        '通院期間の確認漏れ',
        '通院開始日と終了日を確認する'
    ),
    (
        'A074',
        '通院給付金',
        '通院日の重複計上',
        '同一通院日の重複がないか確認する'
    ),
    (
        'A053',
        '診断給付金',
        '診断確定日の確認漏れ',
        '診断書に記載された診断確定日を確認する'
    ),
    (
        'A089',
        '診断給付金',
        '診断書の記載内容の確認漏れ',
        '診断書の必要項目を再確認する'
    )
]

conn = None

try:
    conn = sqlite3.connect('kyufukin.db')
    conn.execute('PRAGMA foreign_keys = ON')
    cursor = conn.cursor()

    cursor.execute('BEGIN IMMEDIATE')

    cursor.executemany('''
        INSERT INTO assessment_errors
        (claim_id, claim_type, error_detail, correct_action)
        SELECT ?, ?, ?, ?
        WHERE NOT EXISTS (
            SELECT 1
            FROM assessment_errors
            WHERE claim_id = ?
              AND claim_type = ?
              AND error_detail = ?
              AND correct_action = ?
        )
    ''', [error + error for error in sample_errors])

    inserted_count = cursor.rowcount

    conn.commit()

    print(f'査定誤り事例を{inserted_count}件登録しました')

except sqlite3.Error as e:
    if conn is not None:
        conn.rollback()

    print('査定誤り事例の登録エラー:', e)
    raise

finally:
    if conn is not None:
        conn.close()
