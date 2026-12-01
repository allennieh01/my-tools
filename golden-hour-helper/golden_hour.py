# 新加坡风光“黄金时刻”小助手
# --------------------------------
# 这个程序做三件事：
#   1. 查新加坡今天和明天的日出、日落时间，算出拍风光最好的两个“黄金时刻”
#      （天文标准定义：太阳在地平线下 4 度到地上 6 度之间，
#       用 Astral 库的天文算法算，不用联网，比“前后一小时”更准）
#   2. 查今天的天气（晴 / 雨、最高最低温度、降雨概率）
#   3. 生成一张 1080 x 1080 的图片（Instagram / Facebook 正方形尺寸），
#      上面写着今天的日期、时间和天气，可以直接发到 Instagram 或 Facebook 上。
#      如果脚本旁边放了一张 background.jpg，就用自己的照片当背景。
#
# 数据来源：日出日落和黄金时刻用 Astral 库本地算；天气来自 Open-Meteo
# （免费接口，不用注册、不用密钥）
# 运行方法：python3 golden_hour.py
# 需要先安装：pip install astral pillow

import json
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# 新加坡市中心的经纬度，和新加坡时区
LAT = 1.3521
LNG = 103.8198
SGT = ZoneInfo("Asia/Singapore")

# 图片大小：1080 x 1080，Instagram / Facebook 正方形
IMG_SIZE = 1080

try:
    from astral import LocationInfo, SunDirection
    from astral.sun import sun as astral_sun, golden_hour as astral_golden_hour
    HAVE_ASTRAL = True
except ImportError:
    HAVE_ASTRAL = False


def get_sun_times(day):
    """用 Astral 库（天文算法，不用联网）算新加坡某一天的日出、日落和黄金时刻。

    黄金时刻是天文标准定义：太阳在地平线下 4 度到地上 6 度之间。
    返回（日出，日落，白天秒数，早上黄金时刻（开始，结束），傍晚黄金时刻（开始，结束））。
    """
    city = LocationInfo("Singapore", "Singapore", "Asia/Singapore", LAT, LNG)
    s = astral_sun(city.observer, date=day, tzinfo=city.timezone)
    morning = astral_golden_hour(
        city.observer, date=day, direction=SunDirection.RISING, tzinfo=city.timezone
    )
    evening = astral_golden_hour(
        city.observer, date=day, direction=SunDirection.SETTING, tzinfo=city.timezone
    )
    sunrise = s["sunrise"]
    sunset = s["sunset"]
    day_length = int((sunset - sunrise).total_seconds())
    return sunrise, sunset, day_length, morning, evening


def fmt(t):
    """把时间格式化成“07:05”这样的样子。"""
    return t.strftime("%H:%M")


# 天气代码（世界气象组织 WMO 代码）对照中文
WEATHER_TEXT = {
    0: "晴", 1: "大致晴", 2: "多云", 3: "阴",
    45: "雾", 48: "雾",
    51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "阵雨", 81: "阵雨", 82: "大阵雨",
    85: "阵雪", 86: "阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "雷阵雨伴冰雹",
}


def get_weather(day):
    """从 Open-Meteo（免费接口，不用注册）取新加坡某一天的天气。

    返回一句话，比如“多云，28–32°C，降雨 30%”。
    查不到就返回 None，程序照常跑，不报错。
    """
    try:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={LAT}&longitude={LNG}"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max"
            f"&timezone=Asia%2FSingapore&start_date={day.isoformat()}"
            f"&end_date={day.isoformat()}"
        )
        with urllib.request.urlopen(url, timeout=15) as resp:
            data = json.load(resp)
        daily = data["daily"]
        code = daily["weather_code"][0]
        tmax = daily["temperature_2m_max"][0]
        tmin = daily["temperature_2m_min"][0]
        rain = daily["precipitation_probability_max"][0]
        text = WEATHER_TEXT.get(code, "天气未知")
        return f"{text}，{tmin:.0f}–{tmax:.0f}°C，降雨 {rain}%"
    except Exception:
        return None


def find_cjk_font(bold=False):
    """找一个能显示中文的字体文件，找不到就返回 None。

    在不同的电脑上找不同的字体：
    Linux 常见的是 Noto Sans CJK，macOS 是苹方，Windows 是微软雅黑。
    """
    import os

    if bold:
        candidates = [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "C:/Windows/Fonts/msyhbd.ttc",
        ]
    else:
        candidates = [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "C:/Windows/Fonts/msyh.ttc",
        ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def make_image(date_text, lines, output="sample.png"):
    """画一张 1080x1080 的图片，把日期、时间和天气写上去。

    返回 True 表示图片用了中文，False 表示用了英文
    （没有中文字体时自动用英文，时间本身不受影响）。
    """
    from PIL import Image, ImageDraw, ImageFont
    import os

    # 背景：如果脚本旁边放了一张 background.jpg（或 .jpeg/.png），
    # 就用自己的照片当背景；没有就画默认的黄昏天空和城市剪影。
    photo_path = None
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("background.jpg", "background.jpeg", "background.png"):
        for folder in (here, "."):
            p = os.path.join(folder, name)
            if os.path.exists(p):
                photo_path = p
                break
        if photo_path:
            break

    img = Image.new("RGB", (IMG_SIZE, IMG_SIZE))
    draw = ImageDraw.Draw(img)

    if photo_path:
        from PIL import ImageOps
        bg = Image.open(photo_path).convert("RGB")
        bg = ImageOps.fit(bg, (IMG_SIZE, IMG_SIZE))
        # 加一层半透明黑色，字才看得清
        dark = Image.new("RGB", (IMG_SIZE, IMG_SIZE), (0, 0, 0))
        img = Image.blend(bg, dark, 0.35)
        draw = ImageDraw.Draw(img)
    else:
        # 黄昏的天空颜色：从上到下由深蓝紫渐变到橙色
        top = (26, 32, 80)       # 深蓝
        middle = (122, 62, 120)  # 紫
        bottom = (255, 150, 80)  # 橙

        # 一行一行画出渐变天空
        for y in range(IMG_SIZE):
            if y < IMG_SIZE // 2:
                # 上半部分：深蓝 -> 紫
                t = y / (IMG_SIZE // 2)
                color = tuple(int(top[i] + (middle[i] - top[i]) * t) for i in range(3))
            else:
                # 下半部分：紫 -> 橙
                t = (y - IMG_SIZE // 2) / (IMG_SIZE // 2)
                color = tuple(int(middle[i] + (bottom[i] - middle[i]) * t) for i in range(3))
            draw.line([(0, y), (IMG_SIZE, y)], fill=color)

        # 画一个落日（圆圆的太阳，带一点光晕），位置靠下一点，别挡住文字
        sun_x, sun_y, sun_r = 540, 720, 70
        for r, c in [(110, (255, 190, 120)), (90, (255, 170, 90)), (70, (255, 210, 130))]:
            draw.ellipse(
                [sun_x - r, sun_y - r, sun_x + r, sun_y + r], fill=c
            )

        # 画城市剪影：底部深色的楼群，带一点亮着灯的窗户
        import random

        random.seed(7)  # 固定种子，每次生成的楼都一样
        base_y = 880
        x = 0
        while x < IMG_SIZE:
            w = random.randint(60, 140)
            h = random.randint(80, 200)
            draw.rectangle([x, base_y - h, x + w, IMG_SIZE], fill=(20, 18, 40))
            for wy in range(base_y - h + 15, base_y - 10, 28):
                for wx in range(x + 12, x + w - 10, 26):
                    if random.random() < 0.4:
                        draw.rectangle([wx, wy, wx + 10, wy + 12], fill=(255, 210, 120))
            x += w + random.randint(4, 18)

    # 准备字体：有中文字体就用中文，没有就用英文
    font_bold_path = find_cjk_font(bold=True)
    font_regular_path = find_cjk_font(bold=False)
    if font_bold_path and font_regular_path:
        font_title = ImageFont.truetype(font_bold_path, 76)
        font_big = ImageFont.truetype(font_bold_path, 52)
        font_text = ImageFont.truetype(font_regular_path, 46)
        chinese = True
    else:
        font_title = ImageFont.load_default(size=76)
        font_big = ImageFont.load_default(size=52)
        font_text = ImageFont.load_default(size=46)
        chinese = False

    def text_center(y, s, font):
        """把一行文字水平居中画在 y 这个高度（带一点阴影，好认）。"""
        box = draw.textbbox((0, 0), s, font=font)
        w = box[2] - box[0]
        left = (IMG_SIZE - w) / 2 - box[0]
        draw.text((left + 3, y + 3), s, font=font, fill=(40, 20, 60))
        draw.text((left, y), s, font=font, fill=(255, 255, 255))

    # 写字：标题、日期，再写每一行时间
    y = 110
    text_center(y, lines[0], font_title)
    y += 120
    text_center(y, lines[1], font_big)
    y += 110
    for line in lines[2:]:
        text_center(y, line, font_text)
        y += 80

    img.save(output)
    return chinese


def main():
    if not HAVE_ASTRAL:
        print("这个程序需要 astral 这个库，请先安装：")
        print("pip install astral")
        return

    today = datetime.now(SGT).date()
    tomorrow = today + timedelta(days=1)
    sunrise, sunset, day_length, morning, evening = get_sun_times(today)
    sunrise2, sunset2, _, morning2, evening2 = get_sun_times(tomorrow)

    weather = get_weather(today)

    # 白天总长度换算成“几小时几分钟”
    hours, remainder = divmod(day_length, 3600)
    minutes = remainder // 60

    # 日期和星期（新加坡时间）
    date_str = sunrise.strftime("%Y年%m月%d日")
    weekday = "星期" + "一二三四五六日"[sunrise.weekday()]
    weekday2 = "星期" + "一二三四五六日"[sunrise2.weekday()]

    # 打印结果
    print(f"新加坡 · {date_str} {weekday}")
    print(f"日出：{fmt(sunrise)}")
    print(f"日落：{fmt(sunset)}")
    print(f"早上黄金时刻：{fmt(morning[0])} – {fmt(morning[1])}")
    print(f"傍晚黄金时刻：{fmt(evening[0])} – {fmt(evening[1])}")
    print(f"白天长度：{hours}小时{minutes}分钟")
    if weather:
        print(f"天气：{weather}")
    print(f"明天（{tomorrow.strftime('%m月%d日')} {weekday2}）："
          f"日出 {fmt(sunrise2)}，日落 {fmt(sunset2)}，"
          f"早上黄金时刻 {fmt(morning2[0])} – {fmt(morning2[1])}，"
          f"傍晚黄金时刻 {fmt(evening2[0])} – {fmt(evening2[1])}")

    # 生成图片：天气那一行代替原来的“白天长度”（终端里两者都有）
    lines = [
        "新加坡 · 黄金时刻",
        f"{date_str} {weekday}",
        f"日出 {fmt(sunrise)}　日落 {fmt(sunset)}",
        f"早上黄金时刻 {fmt(morning[0])} – {fmt(morning[1])}",
        f"傍晚黄金时刻 {fmt(evening[0])} – {fmt(evening[1])}",
        f"天气 {weather}" if weather else f"白天 {hours}小时{minutes}分钟",
    ]
    chinese = make_image(date_str, lines)
    if chinese:
        print("图片已生成：sample.png（中文）")
    else:
        print("图片已生成：sample.png（英文，系统里没有中文字体）")


if __name__ == "__main__":
    main()
