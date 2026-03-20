# cmv.py

プロジェクトディレクトリを移動・リネームしたとき、Claude Code のセッション履歴が引き継がれなくなる問題を解消するツールです。

## 背景

Claude Code はセッション情報を `~/.claude/projects/` 配下に保存しており、ディレクトリ名はプロジェクトのパスを元に生成されます（`/` と `_` を `-` に置換）。

```
/home/user/dev/my_project  →  ~/.claude/projects/-home-user-dev-my-project/
```

そのため、プロジェクトを別の場所に移動すると過去のセッション履歴にアクセスできなくなります。このツールはセッションディレクトリのリネームを自動で行います。

## 使い方

### 通常モード：移動と同時にセッションも更新

`mv` コマンドの代わりに使います。

```bash
python3 cmv.py <移動元> <移動先>
```

```
移動: /home/user/dev/myproject → /home/user/dev/archived/myproject
セッション更新: -home-user-dev-myproject
            → -home-user-dev-archived-myproject
```

- 対応するセッションディレクトリがない場合は、通常の `mv` として動作します
- 移動先が既存ディレクトリの場合は中に入ります（`mv` と同じ挙動）

### チェックモード：過去の移動をまとめて修正

`BASE_DIRS` 配下のセッションディレクトリを一括スキャンし、パスが変わっているものをひとつずつ確認しながらリネームします。

```bash
python3 cmv.py --check
```

```
パスが存在しないセッションディレクトリが 1 件見つかりました。

[要変更] -home-user-dev-myproject
      →  -home-user-dev-archived-myproject
    リネームしますか？ [y/N]: y
    完了。
```

- 移動先候補が見つからない場合は警告のみ表示してスキップ
- 同名のプロジェクトが複数見つかった場合はエラーを表示して中止

## 設定

スクリプト冒頭の `BASE_DIRS` を編集してください。チェックモードのスキャン対象になります。

```python
BASE_DIRS: list[str] = [
    "~/dev",
    # "~/projects",  # 複数指定も可能
]
```

## 前提

- プロジェクト名（ディレクトリ名）は `BASE_DIRS` 内でユニークであること
- Python 3.10 以上 / Linux・WSL
