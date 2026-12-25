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
