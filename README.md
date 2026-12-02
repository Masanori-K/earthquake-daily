# 地震活動日報スターター

## Pythonはどこで動く？
PCでも常設サーバーでもなく、GitHub Actionsの一時的なUbuntuマシンで毎朝動きます。処理後、そのマシンは破棄され、生成したHTMLだけをGitHub Pagesが配信します。

## 初回設定
1. GitHubでpublic repository `earthquake-daily` を作る。
2. ZIP内の全ファイルをリポジトリ直下へアップロードしてcommitする。
3. Settings > Pages > Build and deployment > Source で `GitHub Actions` を選ぶ。
4. Actions > Daily earthquake report > Run workflow を1回押す。
5. `https://ユーザー名.github.io/earthquake-daily/` を開く。

以後、毎日0500JSTに前日分を生成します。schedule実行は数分以上遅れる場合があります。

出力確認：https://Masanori-K.github.io/earthquake-daily/

/reports/yyyy-mm-dd.html(VXSE53)

/catalog/yyyy-mm-dd.html (暫定震源)

/index.html

## 対象
気象庁 防災情報XMLの「震源・震度情報」(VXSE53)と震源リスト
