# Contributing

[English](CONTRIBUTING.md) | [日本語](CONTRIBUTING.ja.md)

ServerPortal / ServerGuard への貢献ありがとうございます。

## 開発

- 依存は Python 3.11 以上の標準ライブラリのみです。pip での追加インストールは不要です。
- テスト: `python -m unittest discover -s tests -v`
- コメント見出しは絵文字付き1行形式（例: `# 📌 ○○`）に統一し、本文は基本的に日本語で書きます。
- コミットメッセージは英語の Conventional Commits 形式を推奨します。

## ルール

- 挙動・コマンド・設定キー・環境変数名を変える場合は、理由と移行方法を PR に明記してください。
- 危険な機能は既定無効の明示 opt-in のままにしてください（安全な既定値）。
- 実ホスト名・実 IP・tailnet 名・パスワード・トークン・Webhook URL を含めないでください。例示は `host-a` / `example.com` 等のプレースホルダに留めてください。
- 脆弱性は公開 Issue ではなく [SECURITY.md](SECURITY.md) の経路で報告してください。

## バージョン管理

- Semantic Versioningに従う。タグはGPG署名付きで、`vX.Y.Z`形式のみを使う。
- 変更は `CHANGELOG.md` の `## [Unreleased]` へ記録し、リリース時に
  その節を `## [X.Y.Z] - YYYY-MM-DD` へ改める。
- バージョン表記（パッケージ定義、README、表示箇所、テスト）は
  タグと同時に揃える。表記が古いままタグを打たない。
- Releaseはタグpushを起点に `.github/workflows/release.yml` が作成し、
  タグと版表記の一致とCHANGELOG該当節の存在を検証する。Release本文は
  該当節の転記とし、本番反映・実機確認の状態を明記する。

## イシューとプルリクエスト

- イシューは小さい話題ごとに一つ作成してください。大きな作業は
  小さい話題へ分けてイシューを切り、親イシューには子イシューへの
  リンクと全体像だけを残してください。
- 作業の節目ごとに、進捗・判断と理由・検証結果・残件をメモとして
  イシューへコメントでまとめて追加してください。イシューを閉じる前に
  結果（コミット、テスト・CI、未確認事項）をコメントし、イシューだけ
  読めば経緯が追える形にしてください。
- イシューテンプレート（バグ報告 / 機能要望 / 作業）を使ってください。
  ラベルは種類 `bug` / `enhancement` / `task` / `documentation`、
  優先度 `priority: high` / `priority: low`、
  状態 `blocked` / `needs decision` です。
- Pull Request は小さく、1イシューの範囲に絞り、`Closes #<番号>` で
  イシューと連携してください。検証結果を書き、CI が緑のときだけ
  マージしてください。
- コミットメッセージは英語の
  [Conventional Commits](https://www.conventionalcommits.org/) 形式で、
  コミットには GPG 署名を付けてください。
- 秘密情報や個人情報をイシュー・Pull Request に書かないでください。
  伏せてから貼ってください。

## 依存関係の更新

- 本体は Python 標準ライブラリだけで動き、第三者依存はありません。
  この前提は CI の `scripts/check_dependencies.py` で守ります
  （依存宣言ファイルの追加や標準ライブラリ外の import で失敗します）。
  監査対象が無い状態で `pip-audit` を空回りさせないための形です。
- 外部依存は GitHub Actions だけです。更新は Dependabot の PR
  （週次、minor/patch はグループ化、major は個別）で提案されます。
  CI が緑のものだけ取り込み、major 更新は変更内容を確認してから
  取り込んでください。
- 第三者依存を足す場合は、宣言ファイルでの直接依存の固定、
  `requirements.lock.txt` での推移的依存の固定、ロック一致
  インストール、CI 依存監査（`pip-audit`）を同じ変更で入れ、
  上記の検査を宣言とロックの一致検査へ置き換えてください。
  監査の除外は、修正版が無い場合だけ理由と確認日を添えて1件ずつ
  入れてください。
- 戻す場合は、更新コミットを revert してください。宣言とロックが
  ある場合は一緒に戻し、片方だけを戻さないでください。
