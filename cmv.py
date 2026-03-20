#!/usr/bin/env python3
"""
cmv.py - mv コマンドの Claude Code 対応ラッパー

【通常モード】ディレクトリを移動すると同時に、対応する Claude Code の
セッションディレクトリも自動でリネームします。

    python3 cmv.py <移動元> <移動先>

【チェックモード】BASE_DIRS 配下のセッションディレクトリを一括確認し、
パスが変わっているものをひとつずつ確認しながらリネームします。

    python3 cmv.py --check
"""

import os
import sys
import shutil
import argparse
from pathlib import Path

# ── 設定 ───────────────────────────────────────────────────────────────────────
# --check 時にスキャン対象とするベースディレクトリ（複数指定可）
BASE_DIRS: list[str] = [
    "~/dev",
]

# Claude Code のプロジェクトディレクトリ
CLAUDE_PROJECTS: str = "~/.claude/projects"
# ───────────────────────────────────────────────────────────────────────────────


def path_to_session_name(path: str) -> str:
    """絶対パスをセッションディレクトリ名に変換する。
    Claude Code は / と _ をどちらも - に変換する。
    例: /home/user/dev/my_project → -home-user-dev-my-project
    """
    return path.replace("/", "-").replace("_", "-")


def base_prefix(base_dir: str) -> str:
    """ベースディレクトリに対応するセッション名プレフィックスを返す。
    例: /home/user/dev → -home-user-dev-
    """
    return path_to_session_name(base_dir.rstrip("/")) + "-"


def scan_actual_dirs(base_dir: str) -> list[str]:
    """ベースディレクトリ配下の全サブディレクトリ（絶対パス）を返す。隠しディレクトリは除外。"""
    result = []
    base = Path(base_dir)
    if not base.is_dir():
        return result
    for entry in base.rglob("*"):
        if entry.is_dir() and not any(p.name.startswith(".") for p in entry.parents if p != base.parent):
            result.append(str(entry.resolve()))
    return result


def session_name_exists_for(actual_path: str, claude_projects: str) -> bool:
    """指定のパスに対応するセッションディレクトリが存在するか確認する。"""
    return os.path.isdir(os.path.join(claude_projects, path_to_session_name(actual_path)))


def possible_basenames(suffix: str) -> set[str]:
    """セッション名サフィックスから、プロジェクト名の候補を列挙する。
    / と _ がどちらも - に変換されるため、ハイフンの区切り位置が曖昧になる。
    全通りの末尾部分を候補として返す。
    例: "tools-my-project" → {"tools-my-project", "my-project", "project"}
    """
    parts = suffix.split("-")
    return {"-".join(parts[i:]) for i in range(len(parts))}


def find_move_candidate(
    orphan_name: str,
    prefix: str,
    all_actual: list[str],
    claude_projects: str,
) -> list[str]:
    """孤立したセッションディレクトリに対して、移動先候補の実ディレクトリを探す。
    セッションディレクトリがまだ存在しないパスのみ候補とする。
    """
    suffix = orphan_name[len(prefix):]
    candidate_names = possible_basenames(suffix)

    return [
        p for p in all_actual
        if os.path.basename(p).replace("_", "-") in candidate_names
        and not session_name_exists_for(p, claude_projects)
    ]


def rename_session(old_name: str, new_name: str, claude_projects: str) -> None:
    """セッションディレクトリをリネームする。"""
    os.rename(
        os.path.join(claude_projects, old_name),
        os.path.join(claude_projects, new_name),
    )


# ── 通常モード（mv ラッパー） ───────────────────────────────────────────────────

def cmd_move(src_arg: str, dest_arg: str) -> None:
    """ディレクトリを移動し、セッションディレクトリも合わせてリネームする。"""
    src = os.path.realpath(src_arg)
    dest_arg = os.path.abspath(dest_arg)

    if not os.path.exists(src):
        print(f"エラー: 移動元が存在しません: {src}", file=sys.stderr)
        sys.exit(1)

    # mv と同様に、移動先が既存ディレクトリなら中に入る
    if os.path.isdir(dest_arg):
        dest = os.path.join(dest_arg, os.path.basename(src))
    else:
        dest = dest_arg

    claude_projects = os.path.expanduser(CLAUDE_PROJECTS)
    old_session_name = path_to_session_name(src)
    old_session_path = os.path.join(claude_projects, old_session_name)
    has_session = os.path.isdir(old_session_path)

    shutil.move(src, dest_arg)
    print(f"移動: {src} → {dest}")

    if has_session:
        new_session_name = path_to_session_name(dest)
        new_session_path = os.path.join(claude_projects, new_session_name)
        if os.path.exists(new_session_path):
            print(f"警告: セッションディレクトリがすでに存在するためスキップ: {new_session_path}", file=sys.stderr)
        else:
            rename_session(old_session_name, new_session_name, claude_projects)
            print(f"セッション更新: {old_session_name}")
            print(f"            → {new_session_name}")


# ── チェックモード（一括スキャン） ─────────────────────────────────────────────

def cmd_check() -> None:
    """BASE_DIRS 配下のセッションディレクトリを確認し、移動済みのものを対話的にリネームする。"""
    claude_projects = os.path.expanduser(CLAUDE_PROJECTS)
    if not os.path.isdir(claude_projects):
        print(f"エラー: Claude プロジェクトディレクトリが見つかりません: {claude_projects}", file=sys.stderr)
        sys.exit(1)

    # ベースディレクトリを展開してプレフィックスを計算
    resolved_bases: list[tuple[str, str]] = []
    for bd in BASE_DIRS:
        resolved = os.path.realpath(os.path.expanduser(bd))
        resolved_bases.append((resolved, base_prefix(resolved)))

    # 監視対象のセッションディレクトリを収集
    monitored: dict[str, tuple[str, str]] = {}  # session_name → (base_dir, prefix)
    for name in os.listdir(claude_projects):
        if not os.path.isdir(os.path.join(claude_projects, name)):
            continue
        for base_dir, pfx in resolved_bases:
            if name.startswith(pfx):
                monitored[name] = (base_dir, pfx)
                break

    if not monitored:
        print("監視対象のセッションディレクトリは見つかりませんでした。")
        return

    # 監視対象ベース配下の全実ディレクトリを収集
    all_actual: list[str] = []
    for base_dir, _ in resolved_bases:
        all_actual.extend(scan_actual_dirs(base_dir))

    # 孤立したセッションディレクトリを検出
    orphans: list[tuple[str, str, str]] = []
    for session_name, (base_dir, pfx) in monitored.items():
        matched = any(path_to_session_name(p) == session_name for p in all_actual)
        if not matched:
            orphans.append((session_name, base_dir, pfx))

    if not orphans:
        print("すべてのセッションディレクトリは最新の状態です。")
        return

    print(f"パスが存在しないセッションディレクトリが {len(orphans)} 件見つかりました。\n")

    has_error = False
    for session_name, base_dir, pfx in orphans:
        candidates = find_move_candidate(session_name, pfx, all_actual, claude_projects)

        if len(candidates) == 0:
            print(f"[警告] {session_name}")
            print(f"       → 移動先の候補が見つかりません（削除済みか監視対象外に移動）")
        elif len(candidates) > 1:
            print(f"[エラー] {session_name}")
            print(f"         → 移動先の候補が複数見つかりました（プロジェクト名が重複している可能性）:")
            for c in candidates:
                print(f"           - {c}")
            has_error = True
        else:
            new_session_name = path_to_session_name(candidates[0])
            print(f"[要変更] {session_name}")
            print(f"      →  {new_session_name}")
            answer = input("    リネームしますか？ [y/N]: ").strip().lower()
            if answer == "y":
                rename_session(session_name, new_session_name, claude_projects)
                print("    完了。")
            else:
                print("    スキップしました。")
        print()

    if has_error:
        print("重複が検出された項目があります。手動で確認してください。")
        sys.exit(1)


# ── エントリポイント ────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="mv コマンドの Claude Code 対応ラッパー",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "使い方:\n"
            "  cmv.py <移動元> <移動先>   ディレクトリを移動し、セッションも更新\n"
            "  cmv.py --check             BASE_DIRS を一括スキャンして対話的にリネーム"
        ),
    )
    parser.add_argument("--check", action="store_true", help="一括チェックモード")
    parser.add_argument("args", nargs="*", metavar="PATH")
    parsed = parser.parse_args()

    if parsed.check:
        if parsed.args:
            parser.error("--check に追加の引数は不要です")
        cmd_check()
    else:
        if len(parsed.args) != 2:
            parser.print_help()
            sys.exit(1)
        cmd_move(parsed.args[0], parsed.args[1])


if __name__ == "__main__":
    main()
