#!/usr/bin/env python3
"""@dont_rush_buy のリール動画（1080x1920・30fps・10秒・無音MP4）を作る。

使い方:
    python3 generate_reel.py            # リール01をこのフォルダに書き出す
    python3 generate_reel.py --reel 02  # リール02（福袋の前に、3つだけ。）
    python3 generate_reel.py --reel 03  # リール03（ふるさと納税、寄付の前に知る6つの事実。）
    python3 generate_reel.py --reel 04  # リール04（ふるさと納税、選べるのはモノだけじゃない。）
    python3 generate_reel.py --reel 05  # リール05（ワンストップ特例、1月10日まで。黒背景）
    python3 generate_reel.py --reel 06  # リール06（楽天とAmazon、初売りの日程。黒背景）
    python3 generate_reel.py --reel 07  # リール07（「最大43.5倍」の中身。黒背景）
    python3 generate_reel.py -o out.mp4 # 書き出し先を指定する

しくみ: Pillow で各シーンを1枚ずつ描き、フレームごとに白とのブレンドで
フェードをかけ、ffmpeg に生のRGBを流し込んで H.264 の MP4 にする。
必要なもの: Python 3, Pillow, numpy, ffmpeg（PATH 上にあること）。
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---- 世界観 ----------------------------------------------------------
W, H, FPS = 1080, 1920, 30
FADE = 0.5                      # フェードイン／アウトの秒数
BG = (0xFF, 0xFF, 0xFF)         # 背景: 真っ白
INK = (0x22, 0x22, 0x22)        # 基本文字: チャコール
ACCENT = (0xC0, 0x39, 0x2B)     # アクセント: くすんだ赤（シーン1の「。」だけ）
MUTED = (0x66, 0x66, 0x66)      # 補足文字: 薄いグレー
MAX_TEXT_W = int(W * 0.78)

# 黒背景のテーマ。白テーマの色をそのまま置き換える（赤は黒の上で読める明るさに少し上げる）
DARK = {"bg": (0x0E, 0x0E, 0x0E), INK: (0xF2, 0xF2, 0xF2),
        MUTED: (0x9A, 0x9A, 0x9A), ACCENT: (0xE0, 0x4B, 0x3C)}
STYLE = {"bg": BG}   # 書き出し中のテーマ。main() で切り替える


def col(c):
    return STYLE.get(c, c)      # 文字を置ける幅（左右に余白を残す）

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")
NOTO_URL = ("https://raw.githubusercontent.com/google/fonts/main/"
            "ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf")

# ---- フォントの自動検出 ------------------------------------------------
# (パス, ttc内の番号) を優先順に並べる。太字は別ファイルを持つものもある。
REGULAR_CANDIDATES = [
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", 0),
    ("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", 0),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
    ("C:/Windows/Fonts/YuGothM.ttc", 0),
    ("C:/Windows/Fonts/meiryo.ttc", 0),
]
BOLD_CANDIDATES = [
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    ("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc", 0),
    ("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 0),
    ("C:/Windows/Fonts/YuGothB.ttc", 0),
    ("C:/Windows/Fonts/meiryob.ttc", 0),
]


def _variable_noto():
    """fonts/ にある Noto Sans JP（可変フォント）。無ければ取得を試みる。"""
    found = sorted(glob.glob(os.path.join(FONT_DIR, "NotoSansJP*.ttf")))
    if found:
        return found[0]
    os.makedirs(FONT_DIR, exist_ok=True)
    dest = os.path.join(FONT_DIR, "NotoSansJP-VF.ttf")
    try:
        urllib.request.urlretrieve(NOTO_URL, dest)
        ImageFont.truetype(dest, 10)  # 壊れたファイルでないか確かめる
        return dest
    except Exception:
        if os.path.exists(dest):
            os.remove(dest)
        return None


def _fc_list_japanese():
    """fontconfig から日本語のゴシック体を探す（最後の手段）。"""
    if not shutil.which("fc-list"):
        return None
    out = subprocess.run(["fc-list", ":lang=ja", "file", "family"],
                         capture_output=True, text=True).stdout
    lines = out.splitlines()
    for want in ("Noto Sans CJK JP", "Noto Sans JP", "IPAexGothic",
                 "IPAGothic", "IPAPGothic", "Gothic"):
        for line in lines:
            if want in line:
                return line.split(":")[0]
    return None


class Fonts:
    """weight（400/700）とサイズを指定して FreeTypeFont を返す。"""

    def __init__(self):
        self.variable = _variable_noto()
        self.regular = self.bold = None
        self.fake_bold = False
        if self.variable:
            self.name = "Noto Sans JP（可変フォント）"
            return
        self.regular = next((c for c in REGULAR_CANDIDATES if os.path.exists(c[0])), None)
        self.bold = next((c for c in BOLD_CANDIDATES if os.path.exists(c[0])), None)
        if not self.regular:
            path = _fc_list_japanese()
            if not path:
                sys.exit("日本語フォントが見つかりません。Noto Sans JP を fonts/ に置いてください。")
            self.regular = (path, 0)
        if not self.bold:
            self.bold, self.fake_bold = self.regular, True
        self.name = os.path.basename(self.regular[0])
        self._cache = {}

    def get(self, size, weight=400):
        if self.variable:
            f = ImageFont.truetype(self.variable, size)
            f.set_variation_by_axes([weight])
            return f
        path, idx = self.bold if weight >= 600 else self.regular
        return ImageFont.truetype(path, size, index=idx)

    def stroke(self, weight):
        """太字ファイルが無いときは、細い縁取りで太さを足す。"""
        return 1 if (self.fake_bold and weight >= 600) else 0


# ---- 折り返しとセンタリング ---------------------------------------------
NO_LINE_START = set("、。，．・：；？！」』）)]】ーぁぃぅぇぉっゃゅょァィゥェォッャュョ")
NO_LINE_END = set("「『（([【")
GOOD_BREAK_AFTER = set("、。」』")


def _width(font, text, tracking):
    return sum(font.getlength(c) for c in text) + tracking * max(len(text) - 1, 0)


def _ok_cut(s, i):
    """i文字目の前で改行してよいか（禁則: 行頭に句読点、行末に「 を置かない）。"""
    return 0 < i < len(s) and s[i] not in NO_LINE_START and s[i - 1] not in NO_LINE_END


def _split_two(s, font, tracking, max_w):
    """2行に分けられるなら、句読点の後ろを優先し、なるべく左右均等な位置で切る。"""
    cuts = [i for i in range(1, len(s)) if _ok_cut(s, i)
            and _width(font, s[:i], tracking) <= max_w
            and _width(font, s[i:], tracking) <= max_w]
    if not cuts:
        return None
    balance = lambda i: abs(_width(font, s[:i], tracking) - _width(font, s[i:], tracking))
    good = [i for i in cuts if s[i - 1] in GOOD_BREAK_AFTER]
    return min(good or cuts, key=balance)


def wrap(text, font, tracking=0, max_w=MAX_TEXT_W):
    """幅に収まるように折り返す。2行で収まるときは句読点や」の後ろで、
    行の長さがそろう位置を選ぶ（1〜2文字だけの行を作らない）。
    3行以上になる長文は、禁則を守りながら詰めて折り返す。"""
    lines = []
    for para in text.split("\n"):
        rest = para
        while rest:
            if _width(font, rest, tracking) <= max_w:
                lines.append(rest)
                break
            cut = _split_two(rest, font, tracking, max_w)
            if cut:
                lines += [rest[:cut], rest[cut:]]
                break
            n = 1  # 入りきる最大の文字数
            while n < len(rest) and _width(font, rest[:n + 1], tracking) <= max_w:
                n += 1
            cut = next((i for i in range(n, 0, -1)
                        if _ok_cut(rest, i) and rest[i - 1] in GOOD_BREAK_AFTER and i > n // 2), None)
            if cut is None:
                cut = next((i for i in range(n, 0, -1) if _ok_cut(rest, i)), n)
            lines.append(rest[:cut])
            rest = rest[cut:]
    return lines


class Block:
    """中央揃えで描く文字のかたまり。accent_last=True なら最後の「。」だけ赤くする。"""

    def __init__(self, text, size, weight=400, color=INK, tracking=0,
                 line_gap=1.6, accent_last=False, gap_before=0, left=False):
        self.text, self.size, self.weight, self.color = text, size, weight, color
        self.tracking, self.line_gap, self.accent_last = tracking, line_gap, accent_last
        self.gap_before = gap_before
        self.left = left  # True: 塊ごと中央に置き、各行は左そろえ（表の列をそろえる）

    def layout(self, fonts):
        self.font = fonts.get(self.size, self.weight)
        self.stroke = fonts.stroke(self.weight)
        # 表（タブ入り）は折り返さず、1行＝1行として扱う
        self.lines = (self.text.split("\n") if "\t" in self.text
                      else wrap(self.text, self.font, self.tracking))
        self.line_h = int(self.size * self.line_gap)
        self.height = self.line_h * len(self.lines)
        return self.height

    def _draw_table(self, draw, top):
        """「左列<TAB>右列」の行を、2列そろえで描く（塊全体は中央）。"""
        rows = [l.split("\t", 1) for l in self.text.split("\n")]
        f, tr = self.font, self.tracking
        col_w = max(_width(f, r[0], tr) for r in rows) + self.size * 1.2
        total_w = col_w + max(_width(f, r[1], tr) for r in rows if len(r) > 1)
        x0 = (W - total_w) / 2
        ascent, descent = f.getmetrics()
        for li, r in enumerate(rows):
            y = top + li * self.line_h + (self.line_h - (ascent + descent)) / 2
            for x, part in ((x0, r[0]), (x0 + col_w, r[1] if len(r) > 1 else "")):
                for ch in part:
                    draw.text((x, y), ch, font=f, fill=col(self.color),
                              stroke_width=self.stroke, stroke_fill=col(self.color))
                    x += f.getlength(ch) + tr

    def draw(self, draw, top):
        if "\t" in self.text:
            return self._draw_table(draw, top)
        ascent, descent = self.font.getmetrics()
        for li, line in enumerate(self.lines):
            lw = _width(self.font, line, self.tracking)
            if self.left:
                lw = max(_width(self.font, l, self.tracking) for l in self.lines)
            x = (W - lw) / 2
            # 行の高さの中央に文字の高さの中央を合わせる
            y = top + li * self.line_h + (self.line_h - (ascent + descent)) / 2
            last_line = li == len(self.lines) - 1
            for ci, ch in enumerate(line):
                color = col(self.color)
                if self.accent_last and last_line and ci == len(line) - 1 and ch == "。":
                    color = col(ACCENT)
                draw.text((x, y), ch, font=self.font, fill=color,
                          stroke_width=self.stroke, stroke_fill=color)
                x += self.font.getlength(ch) + self.tracking


def draw_chrome(d, fonts, chrome, idx, total):
    """黒テーマの飾り：左上にカテゴリ、右上に番号、下に進み具合のバー（赤は使わない）。"""
    small = fonts.get(30, 500)
    d.text((88, 150), chrome, font=small, fill=col(MUTED))
    num = f"{idx + 1:02d} / {total:02d}"
    d.text((W - 88 - small.getlength(num), 150), num, font=small, fill=col(MUTED))
    d.line([(88, 214), (W - 88, 214)], fill=(0x33, 0x33, 0x33), width=2)
    gap, x0, x1, y = 10, 88, W - 88, H - 220
    seg = (x1 - x0 - gap * (total - 1)) / total
    for i in range(total):
        a = x0 + i * (seg + gap)
        fill = (0xF2, 0xF2, 0xF2) if i <= idx else (0x33, 0x33, 0x33)
        d.rectangle([a, y, a + seg, y + 6], fill=fill)


def render_scene(blocks, fonts, chrome=None, idx=0, total=1):
    """ブロックを縦に並べ、全体を画面の上下中央に置いた1枚を返す。"""
    img = Image.new("RGB", (W, H), STYLE["bg"])
    d = ImageDraw.Draw(img)
    if chrome:
        draw_chrome(d, fonts, chrome, idx, total)
    total = sum(b.layout(fonts) + b.gap_before for b in blocks)
    top = (H - total) / 2
    for b in blocks:
        top += b.gap_before
        b.draw(d, top)
        top += b.height
    return np.asarray(img, dtype=np.float32)


# ---- タイムライン ------------------------------------------------------
def logo():
    return [Block("DON'T RUSH.", 84, 700, tracking=14),
            Block("ひと呼吸おく買い物ガイド", 34, 400, color=MUTED, tracking=4, gap_before=48)]


def point(num, main, note=None):
    """番号（小・グレー）＋ためになる一言（太字）＋補足（小・グレー）。"""
    blocks = [Block(num, 36, 500, color=MUTED, tracking=6),
              Block(main, 60, 700, line_gap=1.7, gap_before=56)]
    if note:
        blocks.append(Block(note, 36, 400, color=MUTED, line_gap=1.8, gap_before=72))
    return blocks


def examples(num, title, rows, compact=False):
    """見出し＋「条件（グレー）→ 金額（太字）」の並び。目安表やモデルケース用。"""
    blocks = [Block(num, 36, 500, color=MUTED, tracking=6),
              Block(title, 56, 700, gap_before=56)]
    for i, (label, amount) in enumerate(rows):
        if compact:  # 表として「年収300万円　約2万9千円」を左そろえで並べる
            continue
        else:
            blocks.append(Block(label, 36, 400, color=MUTED, gap_before=64 if i == 0 else 36))
            blocks.append(Block(amount, 52, 700, line_gap=1.5))
    if compact:
        blocks.append(Block("\n".join(f"{l}　{a}" for l, a in rows), 44, 500,
                            line_gap=1.9, gap_before=64, left=True))
    return blocks


def sequence(items):
    """(表示秒数, ブロック) の並びを、(開始秒, 終了秒, ブロック) に変換する。"""
    out, t = [], 0.0
    for dur, blocks in items:
        out.append((t, t + dur, blocks))
        t += dur
    return out


# リールごとの見た目。theme: "dark" で黒背景、chrome: 左上に出すカテゴリ名
REEL_STYLE = {
    "05": {"theme": "dark", "chrome": "ふるさと納税｜申請"},
    "06": {"theme": "dark", "chrome": "楽天・Amazon｜初売り"},
    "07": {"theme": "dark", "chrome": "楽天｜初売り"},
    "08": {"theme": "dark", "chrome": "ふるさと納税｜今日が締切"},
}


# 番号ごとのリール。各シーンは (開始秒, 終了秒, ブロック)。赤は accent_last の「。」だけ。
REELS = {
    "01": [
        (0.0, 2.5, [Block("急がないでください。", 76, 700, accent_last=True)]),
        (2.5, 5.5, [Block("欲しかったのは、モノではなく、", 40, 400),
                    Block("「得をした気分」だったのかもしれません。", 58, 700,
                          line_gap=1.7, gap_before=72)]),
        (5.5, 8.0, [Block("もし今、迷っているなら。\n今日はそのまま、閉じてみてください。",
                          46, 500, line_gap=2.2)]),
        (8.0, 10.0, logo()),
    ],
    # 福袋・初売りの前に見てほしい、ためになる3つの言葉（約16.5秒）
    "02": [
        (0.0, 2.5, [Block("福袋の前に、\n3つだけ。", 80, 700, line_gap=1.6, accent_last=True)]),
        (2.5, 6.0, point("01", "値段ではなく、\n使う回数で考える。",
                         "1万円でも100回使えば、\n1回100円です。")),
        (6.0, 9.0, point("02", "「安いから」以外の理由を、\nひとつ言えますか。")),
        (9.0, 12.0, point("03", "福袋がなくても、\nその店で買いたいですか。")),
        (12.0, 14.5, [Block("迷ったら、\n今年は見送っても大丈夫です。", 50, 500, line_gap=2.0)]),
        (14.5, 16.5, logo()),
    ],
    # ふるさと納税、寄付の前に知る6つの事実（約70秒）。事実だけを書く。事実は楽天ふるさと納税の公式ページで確認
    # （2026-12-26）：furusato/ furusato/guide/about/ furusato/guide/tax/
    # furusato/guide/simulation/（控除限度額の目安表）
    "03": sequence([
        (3.0, [Block("ふるさと納税、\n寄付の前に知る\n6つの事実。", 80, 700, line_gap=1.6, accent_last=True)]),
        (5.0, point("01", "自己負担は、\n2,000円だけ。",
                    "6万円を寄付すると、5万8千円が\n所得税と住民税から引かれます。\n（上限の範囲内のとき）")),
        # ---- 上限のはなし：小学生でもわかるように、1場面に1つずつ ----
        (4.5, point("02　上限のはなし 1/7", "上限って、なに？",
                    "2,000円の負担だけで済む、\n寄付のいちばん大きい金額です。")),
        (5.5, point("02　上限のはなし 2/7", "コップで\n考えてみます。",
                    "コップの大きさ ＝ 上限\n入れる水 ＝ 寄付するお金\nあふれた水は、戻ってきません。")),
        (5.0, point("02　上限のはなし 3/7", "コップの大きさは、\n人によって違います。",
                    "目安表では、お給料が多いほど大きく、\n養う家族が多いほど小さくなっています。")),
        (7.0, examples("02　上限のはなし 4/7", "たとえば、こんな人。", [
            ("独身・年収300万円", "約2万9千円"),
            ("夫婦と小学生1人・年収500万円", "約5万1千円"),
            ("共働きと高校生1人・年収750万円", "約11万2千円"),
        ])),
        (7.0, examples("02　上限のはなし 5/7", "独身・共働きの人の目安。", [
            ("年収300万円", "約2万9千円"),
            ("年収400万円", "約4万3千円"),
            ("年収500万円", "約6万3千円"),
            ("年収600万円", "約7万9千円"),
            ("年収700万円", "約11万円"),
        ], compact=True)),
        (5.5, point("02　上限のはなし 6/7", "表の金額は、\nあくまで目安です。",
                    "住宅ローン控除や医療費控除がある人は、\n表とは上限が変わります。\n自分の上限は、シミュレーターで計算できます。")),
        (4.5, point("02　上限のはなし 7/7", "上限を超えても、\n寄付はできます。",
                    "ただし、超えた分は控除されません。\nコップからあふれた水と同じです。")),
        # ---- ここまで上限のはなし ----
        (4.5, point("03", "年末は、\n申込みが集中します。",
                    "返礼品の品切れや、届くまでに\n時間がかかることがあります。")),
        (4.5, point("04", "2026年分の締切は、\n12月31日 23:59。",
                    "1月1日からの寄付は、\n2027年分になります。")),
        (5.0, point("05", "確定申告がいらない会社員で、\n5自治体以内なら、\nワンストップ特例。",
                    "申請は、翌年1月10日まで。\n確定申告をすると、特例は無効になり\nすべて確定申告で申告します。")),
        (4.5, point("06", "ポータルサイトのポイントは、\nもう付きません。",
                    "2025年10月1日から、ポータルサイトの\nポイント付与はなくなりました。")),
        (3.0, [Block("12月26日時点の情報です。", 44, 500),
               Block("くわしくは、各サイトや\n自治体の案内をご確認ください。", 36, 400,
                     color=MUTED, line_gap=1.8, gap_before=48)]),
        (2.0, logo()),
    ]),
    # ふるさと納税は「寄付」。返礼品だけでなく、使い道で選べるという事実（約43秒）。
    # 事実は楽天ふるさと納税の公式ページで確認（2026-12-26）：furusato/guide/
    # furusato/guide/about/ furusato/purpose/。おすすめはしない（固定ルール）。
    "04": sequence([
        (3.0, [Block("ふるさと納税、\n選べるのは\nモノだけじゃない。", 76, 700, line_gap=1.6, accent_last=True)]),
        (5.0, point("01", "そもそも、\n「寄付」です。",
                    "自分の意思で、応援したい自治体を選んで\n寄付する制度です。")),
        (5.5, point("02", "寄付先は、\n生まれ故郷でなくてもいい。",
                    "全国どの自治体でも、複数の自治体でも。\n家族や友達の出身地、旅行で行った場所も\n選べます。")),
        (5.0, point("03", "寄付金の使い道を、\n選べます。",
                    "多くの自治体が、使い道を\n指定できるようにしています。")),
        (6.5, [Block("03", 36, 500, color=MUTED, tracking=6),
               Block("たとえば、こんな使い道。", 56, 700, gap_before=56),
               Block("子育て支援\n教育・文化・スポーツ\n社会福祉・医療・健康\n自然環境保護\n防災\n観光", 44, 500,
                     line_gap=1.9, gap_before=64, left=True),
               Block("楽天ふるさと納税の「寄付金の用途から探す」より", 30, 400, color=MUTED, gap_before=48)]),
        (5.5, point("04", "返礼品にも、\n使い道が決まっています。",
                    "楽天ふるさと納税では、返礼品ごとに\n寄付金の使い道が設定されていて、\n使い道から探すこともできます。")),
        (5.5, point("05", "クラウドファンディング型も\nあります。",
                    "地域の取り組みや課題に、直接寄付できます。\n寄付や控除の手続きは、\nふつうのふるさと納税と同じです。")),
        (3.5, [Block("あなたは、\nどこを応援しますか。", 60, 700, line_gap=1.8)]),
        (3.0, [Block("12月26日時点の情報です。", 44, 500),
               Block("くわしくは、各サイトや\n自治体の案内をご確認ください。", 36, 400,
                     color=MUTED, line_gap=1.8, gap_before=48)]),
        (2.0, logo()),
    ]),
    # ワンストップ特例の申請期限（黒背景・約27秒）。事実は楽天ふるさと納税の公式ページで確認
    # （2026-12-26）：furusato/guide/tax/
    "05": sequence([
        (3.0, [Block("ワンストップ特例、\n1月10日まで。", 80, 700, line_gap=1.6, accent_last=True),
               Block("ふるさと納税の申請期限", 36, 400, color=MUTED, tracking=4, gap_before=72)]),
        (6.0, [Block("使えるのは、\n2つとも当てはまる人。", 58, 700, line_gap=1.7),
               Block("□　1年間の寄付先が、5自治体以下\n□　ほかに確定申告をする必要がない", 40, 500,
                     line_gap=2.0, gap_before=88, left=True)]),
        (6.0, [Block("申請の期限。", 58, 700),
               Block("オンライン\t1月10日 23:59まで\n郵送\t1月10日 必着", 44, 500,
                     line_gap=2.0, gap_before=88, left=True),
               Block("オンライン申請は、サービス導入自治体のみ", 32, 400, color=MUTED, gap_before=72)]),
        (5.0, point("", "確定申告をすると、\n特例は無効になります。",
                    "そのときは、すべての寄付を\n確定申告で申告します。")),
        (5.0, point("", "引越しや名前の変更が\nあったら。",
                    "申請後でも、1月10日までに\n変更の手続きが必要です。")),
        (3.0, [Block("12月26日時点の情報です。", 44, 500),
               Block("くわしくは、各サイトや\n自治体の案内をご確認ください。", 36, 400,
                     color=MUTED, line_gap=1.8, gap_before=48)]),
        (2.0, logo()),
    ]),
    # 楽天とAmazonの初売りの日程（黒背景・約33秒）。事実は各社の公式ページで確認（2026-12-27）：
    # event.rakuten.co.jp/newyear/campaign/pointup/  www.amazon.co.jp/events/hatsuuri
    "06": sequence([
        (3.0, [Block("楽天とAmazon、\n初売りの日程。", 80, 700, line_gap=1.6, accent_last=True),
               Block("12月27日時点で、公式ページに出ている日程", 34, 400, color=MUTED, gap_before=72)]),
        (6.5, [Block("楽天市場", 36, 500, color=MUTED, tracking=6),
               Block("新春ポイントアップ祭", 58, 700, gap_before=40),
               Block("エントリー\t12/26(土)10:00〜1/3(日)23:59\n対象期間\t1/1(金)0:00〜1/3(日)23:59", 38, 500,
                     line_gap=2.0, gap_before=80, left=True),
               Block("エントリー前の買い物は、対象になりません", 32, 400, color=MUTED, gap_before=64)]),
        (6.5, [Block("Amazon", 36, 500, color=MUTED, tracking=6),
               Block("スマイルSale 初売り", 58, 700, gap_before=40),
               Block("開催\t1/3(日)9:00〜1/7(木)23:59\nエントリー\t12/29(火)0:00から開始予定", 38, 500,
                     line_gap=2.0, gap_before=80, left=True),
               Block("エントリーは、ポイントアップキャンペーンの分です", 32, 400, color=MUTED, gap_before=64)]),
        (6.0, [Block("並べると、こうなります。", 58, 700),
               Block("1/1(金)\t楽天\n1/2(土)\t楽天\n1/3(日)\t楽天・Amazon\n1/4(月)〜1/7(木)\tAmazon", 42, 500,
                     line_gap=2.1, gap_before=88, left=True)]),
        (5.0, point("", "重なるのは、\n1月3日だけ。",
                    "1月3日の9:00〜23:59は、\n両方の期間に入っています。")),
        (3.5, [Block("12月27日時点の情報です。", 44, 500),
               Block("条件は、楽天・Amazonの\n公式ページでご確認ください。", 36, 400,
                     color=MUTED, line_gap=1.8, gap_before=48)]),
        (2.0, logo()),
    ]),
    # 「最大43.5倍」の中身（黒背景・約45秒）。事実は楽天の公式ページで確認（2026-12-27）：
    # event.rakuten.co.jp/newyear/campaign/pointup/ ・ event.rakuten.co.jp/campaign/point-up/everyday/point/
    # point.rakuten.co.jp/guidance/terms/。分かりづらい言葉は同じ場面か直後で説明（固定ルール）
    "07": sequence([
        (3.0, [Block("「最大43.5倍」の\n中身。", 80, 700, line_gap=1.6, accent_last=True),
               Block("楽天 新春ポイントアップ祭（1/1〜1/3）", 34, 400, color=MUTED, gap_before=72)]),
        (5.0, point("", "このキャンペーンで\n上がるのは、最大7倍。",
                    "キャンペーン名は\n「エントリーでポイント最大7倍」。\n\nエントリー＝キャンペーンページのボタンで、\n参加を登録すること。")),
        (5.5, [Block("7倍になるのは、\n合計45,000円以上。", 58, 700, line_gap=1.7),
               Block("5,000円以上\t2倍\n10,000円以上\t3倍\n30,000円以上\t5倍\n45,000円以上\t7倍", 44, 500,
                     line_gap=1.9, gap_before=80),
               Block("税込・期間中の合計。送料は含みません", 32, 400, color=MUTED, gap_before=56)]),
        (5.0, point("", "43.5倍までの残りは、\n別の条件。",
                    "ショップごとの上乗せや、SPUなど。")),
        (6.0, point("", "SPUって？",
                    "スーパーポイントアッププログラムの略。\n楽天カードや楽天モバイルなど、\n楽天のサービスを使うと、楽天市場での\n買い物のポイント倍率が上がる仕組みです。\n条件はサービスごとに違います。")),
        (5.0, point("", "ショップごとの\n上乗せって？",
                    "楽天市場の各ショップが、商品ごとに\n2倍〜20倍のポイントアップを\n設定しています。")),
        (5.5, point("", "特典ポイントの上限は、\n5,000ポイント。",
                    "特典ポイント＝ふだんの1倍（1%）とは別に、\nキャンペーンで上乗せされる分。\n7倍のとき、計算上は\n税抜 約83,334円で上限に届きます。")),
        (5.0, point("", "もらえるのは、\n期間限定ポイント。",
                    "使える期限が決まっているポイント。\n今回は2027年3月31日 23:59まで。\n期限を過ぎると使えません。")),
        (3.0, [Block("その買い物、\n倍率がなくても\n買いますか。", 64, 700, line_gap=1.7)]),
        (3.0, [Block("12月27日時点の情報です。", 44, 500),
               Block("条件は、楽天の\n公式ページでご確認ください。", 36, 400,
                     color=MUTED, line_gap=1.8, gap_before=48)]),
        (2.0, logo()),
    ]),
    # ふるさと納税、今日が締切（黒背景・約42秒）。事実は楽天ふるさと納税の公式ページで確認（2026-12-31）：
    # event.rakuten.co.jp/furusato/ ・ /furusato/guide/about/ ・ /furusato/guide/simulation/ ・ /furusato/guide/tax/
    "08": sequence([
        (3.0, [Block("ふるさと納税、\n今日が締切。", 80, 700, line_gap=1.6, accent_last=True),
               Block("2026年分の受付は、今夜23:59まで\n（楽天ふるさと納税）", 34, 400, color=MUTED,
                     line_gap=1.8, gap_before=72)]),
        (5.5, point("", "控除されるのは、\n2,000円を超えた分。",
                    "控除＝払う税金（所得税と住民税）から、\nその分を引いてもらうこと。\n\n6万円の寄付なら、5万8千円。\n（上限の範囲内のとき）")),
        (5.0, point("", "税金を納めていない人は、\n控除を受けられません。",
                    "控除を受けるには、\n所得税や住民税を\n納めている必要があります。")),
        (5.5, point("", "上限を超えた分は、\n控除されません。",
                    "上限＝2,000円の負担だけで済む、\n寄付のいちばん大きい金額。\n\n寄付そのものに、上限はありません。")),
        (5.0, point("", "年末は、\n申込みが集中します。",
                    "返礼品の品切れや、\n届くまでに時間がかかることがあります。")),
        (6.5, [Block("寄付のあとは、\n1月10日まで。", 60, 700, line_gap=1.7),
               Block("ワンストップ特例＝確定申告をしなくても\n控除を受けられる仕組み。", 34, 400, color=MUTED,
                     line_gap=1.8, gap_before=64),
               Block("オンライン\t1月10日 23:59まで\n郵送\t1月10日 必着", 40, 500,
                     line_gap=1.9, gap_before=56, left=True),
               Block("条件：寄付先が5自治体以下で、\nほかに確定申告をする必要がないこと", 32, 400, color=MUTED,
                     line_gap=1.8, gap_before=56)]),
        (4.0, point("", "ポイントは、\n付きません。",
                    "2025年10月1日から、\nポータルサイトによる\nポイント付与はなくなりました。")),
        (3.0, [Block("その寄付、\n上限の内側ですか。", 64, 700, line_gap=1.7)]),
        (3.0, [Block("12月31日時点の情報です。", 44, 500),
               Block("条件は、楽天ふるさと納税や\n自治体の案内でご確認ください。", 36, 400,
                     color=MUTED, line_gap=1.8, gap_before=48)]),
        (2.0, logo()),
    ]),
}


def opacity(t, start, end):
    """0.5秒でフェードイン → 表示維持 → 0.5秒でフェードアウト。
    ただし最初のシーン（start=0）はフェードインしない。0秒目が白一色だと、
    Instagramのサムネイル（プロフィールの一覧）が真っ白になるため。"""
    if t < start or t >= end:
        return 0.0
    fade_in = 1.0 if start == 0 else (t - start) / FADE
    return max(0.0, min(1.0, fade_in, (end - t) / FADE))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reel", default="01", choices=sorted(REELS), help="書き出すリールの番号")
    ap.add_argument("-o", "--output", help="書き出し先（省略時は output_dont_rush_reel_<番号>.mp4）")
    args = ap.parse_args()
    args.output = args.output or os.path.join(HERE, f"output_dont_rush_reel_{args.reel}.mp4")
    timeline = REELS[args.reel]
    duration = max(end for _, end, _ in timeline)

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        sys.exit("ffmpeg が見つかりません。インストールしてから実行してください。")

    fonts = Fonts()
    print("フォント:", fonts.name)
    style = REEL_STYLE.get(args.reel, {})
    if style.get("theme") == "dark":
        STYLE.clear(); STYLE.update(DARK)
    chrome = style.get("chrome")
    n = len(timeline)
    # 飾りは最初（表紙）と最後（ロゴ）以外の場面に付ける
    scenes = [(s, e, render_scene(blocks, fonts,
                                  chrome if chrome and 0 < i < n - 1 else None, i - 1, n - 2))
              for i, (s, e, blocks) in enumerate(timeline)]
    white = np.full((H, W, 3), STYLE["bg"], dtype=np.float32)  # フェードの土台（テーマの背景色）

    cmd = [ffmpeg, "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", args.output]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n_frames = int(round(duration * FPS))
    for i in range(n_frames):
        t = i / FPS
        frame = white
        for start, end, img in scenes:
            a = opacity(t, start, end)
            if a > 0:
                frame = white + (img - white) * a
                break
        proc.stdin.write(frame.round().astype(np.uint8).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg での書き出しに失敗しました。")
    print("書き出し:", args.output, f"({n_frames}フレーム)")

    # カバー画像（最初のシーンそのまま）。リール投稿時に「カバーを編集」→「カメラロールから追加」で使う
    cover = os.path.join(HERE, f"cover_dont_rush_reel_{args.reel}.jpg")
    Image.fromarray(scenes[0][2].round().astype(np.uint8)).save(cover, quality=95)
    print("カバー:", cover)


if __name__ == "__main__":
    main()
