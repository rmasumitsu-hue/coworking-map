# coworking-map

Instagram @otoku_okanyade で、楽天市場のお得情報（公式ページで確認した正しい情報）を発信するためのリポジトリ。もともとはコワーキングのお得情報用に作った。

## Instagram投稿を作るとき

- 必ず `instagram/GUIDELINES.md` に従う。
- **イラストは「いらすとや」の素材で固定**する（1投稿20点まで、素材ファイルはコミットしない）。
- 画像は `instagram/templates/deal-post.html` をもとに作り、`instagram/posts/<番号>-<内容>.jpg` に書き出す。キャプションは同じ名前の `-caption.txt`。
- 楽天のお得情報は、楽天の公式ページ（event.rakuten.co.jp など）で期間・倍率・上限・エントリー要否を確認し、出典URLと確認日を残してから載せる。
- 公開する前に、必ずユーザーに確認する。

## アカウントは2つある（混ぜない）

- @otoku_okanyade：楽天のお得情報。ルールは `instagram/GUIDELINES.md`、投稿は `instagram/posts/`。
- @dont_rush_buy：衝動買いを止める逆張りアカウント（白背景・静かな敬語・イラストなし）。ルールは `dont_rush_buy/GUIDELINES.md`、投稿は `dont_rush_buy/posts/<番号>-<内容>/` にページごとのHTMLとJPEGを置く。
