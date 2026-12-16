"""Lấy giá bán ra / mua vào và ghi thêm một dòng vào data.json nếu giá hoặc giờ cập nhật có thay đổi."""
import json, re, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}
num = lambda t: int(re.sub(r"[^\d]", "", t) or 0)

def fetch(url, tries=3, timeout=15):
    last = None
    for i in range(1, tries + 1):
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            print("  %s lần %d: HTTP %s, %d byte" % (url, i, r.status_code, len(r.content)))
            r.raise_for_status()
            r.encoding = "utf-8"
            return r.text
        except Exception as e:
            last = e
            print("  %s lần %d lỗi: %s: %s" % (url, i, type(e).__name__, e))
            if i < tries:
                time.sleep(3 * i)
    raise last

def knp():
    html = fetch("https://kimnganphuc.vn/")
    soup = BeautifulSoup(html, "html.parser")
    for tr in soup.find_all("tr"):
        c = [x.get_text(" ", strip=True) for x in tr.find_all(["td", "th"])]
        if len(c) >= 3 and "nhẫn ép vỉ kim ngân phúc" in c[0].lower():
            m = re.search(r"Cập nhật\s*(?:lúc)?\s*(\d{1,2}:\d{2})", soup.get_text(" "))
            d = {"buy": num(c[1]), "sell": num(c[2]), "t": m.group(1).zfill(5) if m else ""}
            if not d["buy"] or not d["sell"]:
                raise RuntimeError("Giá KNP trống: %s" % c)
            return d
    raise RuntimeError("Không tìm thấy dòng Nhẫn ép vỉ Kim Ngân Phúc (HTML %d byte)" % len(html))

def time_after(text, label):
    """Giờ HH:MM ngay sau nhãn, chịu được cả hai kiểu: '11:03 16/12/2026' và '2026-12-16 11:03:00'."""
    i = text.find(label)
    if i < 0:
        return ""
    m = re.search(r"(\d{1,2}:\d{2})", text[i + len(label): i + len(label) + 60])
    return m.group(1).zfill(5) if m else ""

def kgb():
    html = fetch("https://baotinmanhhai.vn/bang-gia-vang")
    text = BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for i, l in enumerate(lines):
        if l.lower() == "kim gia bảo 24k":
            nums = []
            for x in lines[i + 1:i + 8]:
                if re.fullmatch(r"[+-]?[\d.,]+", x):
                    nums.append(x)
                elif nums:
                    break
            if nums and re.fullmatch(r"\d{2}\.\d{1,2}", nums[0]):
                nums = nums[1:]          # bỏ cột hàm lượng (99.99)
            if len(nums) >= 2:
                chg = 0
                if len(nums) >= 3:
                    chg = num(nums[2]) // 1000 * (-1 if nums[2].startswith("-") else 1)
                d = {"buy": num(nums[0]), "sell": num(nums[1]), "t": time_after(text, "Cập nhật lúc"), "chg": chg}
                if not d["buy"] or not d["sell"]:
                    raise RuntimeError("Giá KGB trống: %s" % nums)
                return d
    i = html.find("Kim Gia")
    print("DEBUG: HTML %d byte, có 'Kim Gia' = %s, đoạn quanh: %s" % (len(html), i >= 0, html[max(0, i - 80):i + 250] if i >= 0 else "(không có)"))
    raise RuntimeError("Không tìm thấy dòng Kim Gia Bảo 24K")

def safe(name, fn):
    try:
        d = fn()
        print("%s: %s" % (name, d))
        return d
    except Exception as e:
        print("LỖI %s: %s: %s" % (name, type(e).__name__, e))
        return None

def main():
    log = json.load(open("data.json", encoding="utf-8"))
    last = log[0] if log else None
    k, g = safe("KNP", knp), safe("KGB", kgb)
    if not k and not g:
        raise RuntimeError("Cả hai trang đều không đọc được")
    for name, got, key in (("KNP", k, "knp"), ("KGB", g, "kgb")):
        if not got:
            if not last:
                raise RuntimeError("Chưa có dữ liệu cũ để dùng thay %s" % name)
            print("CẢNH BÁO: %s lỗi, tạm giữ giá cũ (giờ cập nhật cũ vẫn hiển thị trên trang)" % name)
    k = k or last["knp"]
    g = g or last["kgb"]
    new = {"date": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y"), "knp": k, "kgb": g}
    key = lambda e: (e["knp"]["buy"], e["knp"]["sell"], e["knp"]["t"], e["kgb"]["buy"], e["kgb"]["sell"], e["kgb"]["t"])
    if last and key(last) == key(new):
        print("Không có thay đổi, không thêm dòng mới")
        return
    log.insert(0, new)
    json.dump(log[:400], open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Đã thêm:", new)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("LỖI:", e)
        sys.exit(1)
