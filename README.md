<div align="center">

# lerne-Deutsch

> Ứng dụng luyện tiếng Đức A1 bằng bài tập tự sinh, ưu tiên chủ đề bạn hay sai.

**Nội dung viết bằng YAML, mỗi lượt luyện tự dồn vào điểm yếu dựa trên lịch sử trả lời.**

<sub>Python 3 · Streamlit · SQLite (chạy cục bộ)</sub>

</div>

---

## Cài đặt và sử dụng

```bash
pip install -r requirements.txt
streamlit run app.py
```

Chạy test logic (không cần framework):

```bash
python test_core.py
```

Mỗi lượt gồm 10, 20 hoặc 50 câu. Kết quả từng câu được ghi vào `data.db` (SQLite, tạo tự động, không đưa lên git).

---

## Dự án làm gì

| Lớp | Nội dung |
|---|---|
| Nội dung | File YAML trong [content/](content/) theo từng Lektion: từ vựng, động từ, mẫu câu, bài tập sách. |
| Dạng bài | [core.py](core.py) sinh 13 dạng: từ vựng hai chiều, nối 5 từ với nghĩa, der/die/das, số nhiều, chia động từ, trắc nghiệm, điền câu, sắp xếp câu, dịch, bài tập sách, số ↔ chữ. |
| Chấm điểm | So khớp chuẩn hóa (ä/ö/ü/ß ≡ ae/oe/ue/ss, bỏ dấu câu). Nhận nhiều đáp án: thứ tự câu có "am Tag", từ đồng nghĩa, số đếm tách bằng `-`. Câu sai hiện chữ sai tô đỏ. |
| Chọn câu | Không chia cố định theo dạng bài. Chọn theo tag yếu, độ phủ (tag/chủ đề chưa kiểm tra), rồi câu từng sai. Câu sai được hỏi lại một lần trong lượt. |
| Số đếm | Chọn số theo nhóm cỡ và theo thành phần hay sai (`zehn`, `siebzig`, `tausend`…). |
| Giao diện | [app.py](app.py) (Streamlit): Enter để nộp/qua câu, nút ä/ö/ü/ß, trang Metrics (kỹ năng, heatmap, xu hướng theo lượt), log qua [db.py](db.py). |

### Giới hạn được nêu rõ

- Nghĩa tiếng Việt trong các file `*_netzwerk_*.yaml` do AI dịch từ danh sách từ của sách, chưa được người bản ngữ kiểm tra.
- Đáp án bài tập khi sách không kèm lời giải lấy theo kiến thức ngữ pháp A1, có thể sai sót.
- Nội dung mới chỉ gồm Lektion 1–3.
- Chưa có spaced repetition theo lịch; ưu tiên điểm yếu dựa trên tỉ lệ sai gần đây, độ phủ và lịch sử từng câu.
- Phím Enter dùng đoạn JS nhúng vào trang; chưa kiểm thử trên mọi trình duyệt.

---

## Cách hoạt động

1. `core.load()` đọc và kiểm tra toàn bộ YAML trong `content/`.
2. `core.pick()` chọn tag, chủ đề rồi câu theo điểm yếu và độ phủ; `core.weighted_numbers()` chọn số đếm.
3. `core.make_question()` dựng câu hỏi; `core.grade()` chấm.
4. `db.log()` ghi kết quả; thống kê điểm yếu đọc lại từ `data.db`.

## Cấu trúc repository

```
app.py            # giao diện Streamlit
core.py           # nạp nội dung, sinh câu hỏi, chấm điểm, chọn điểm yếu
db.py             # SQLite log
test_core.py      # test bằng assert
content/          # YAML theo Lektion
requirements.txt
```

## Giấy phép

Chưa chọn license. Nội dung lấy từ giáo trình Netzwerk neu A1 chỉ dùng để học cá nhân; không phân phối lại tài liệu gốc.

---

<div align="center"><sub>Viel Erfolg beim Lernen!</sub></div>
