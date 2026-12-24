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

Phần test LanguageTool tự bỏ qua nếu máy không có Java.

Bài viết tự do dùng thêm [LanguageTool](https://languagetool.org) (tùy chọn): cần Java 17+ và `pip install language_tool_python` (lần đầu tự tải LanguageTool, hàng trăm MB). Thiếu thì app vẫn chạy và chỉ chấm checklist.

Game "Meine Stadt" (hiện chỉ có Lektion 1) chạy trên trình duyệt, không cần server:

```bash
python game/build_data.py                      # sinh game/game/data.js từ YAML
python -m http.server -d game/game 8000        # máy tính: http://localhost:8000, điện thoại cùng Wi-Fi: http://<IP máy tính>:8000
```

Đưa lên web có đăng nhập (Cloudflare Pages + Access):

1. `npx wrangler login`, rồi `npx wrangler pages deploy game/game --project-name <tên>`.
2. Trong Cloudflare Zero Trust → Access → Applications, tạo ứng dụng Self-hosted cho cả `<tên>.pages.dev` và `*.<tên>.pages.dev`, policy chỉ cho phép email của bạn.
3. Mở link bằng cửa sổ ẩn danh để kiểm tra là bị đòi đăng nhập.

Mỗi lượt gồm 10, 20 hoặc 50 câu. Kết quả từng câu được ghi vào `data.db` (SQLite, tạo tự động, không đưa lên git).

---

## Dự án làm gì

| Lớp | Nội dung |
|---|---|
| Nội dung | File YAML trong [content/](content/) theo từng Lektion: từ vựng, động từ, mẫu câu, bài tập sách. Các mục `pairs` (nối cột), `texts` (hộp từ), `sorts` (xếp nhóm), `dialogs` (hội thoại), `reads` (đọc hiểu richtig/falsch) mô phỏng cách ra bài của Übungsbuch. |
| Game | [game/](game/): phố Đức pixel 5 địa điểm cho Lektion 1. Phải chào đúng theo giờ trong game và chào tạm biệt đúng du/Sie; mỗi câu khó dần (chọn → ghép → gõ), câu sai được hỏi lại; có giọng đọc tiếng Đức của trình duyệt, bài nghe số và bài viết; bảng chỉ số (tỉ lệ đúng và độ phủ theo kỹ năng, địa điểm, câu sai nhiều nhất, theo ngày). Dựng trong project [Game-Anything](https://github.com/HKUDS/Game-Anything) (chế độ Native). |
| Dạng bài | [core.py](core.py) sinh 29 dạng: từ vựng hai chiều, nối 5 từ với nghĩa, chọn từ khác nhóm, der/die/das, số nhiều, chia động từ, trắc nghiệm, điền câu, gõ chủ ngữ hoặc động từ còn thiếu (gợi ý chữ cái đầu), chọn câu đúng ngữ pháp, tìm từ sai trong câu, sắp xếp câu (bấm từng từ), dịch, bài tập sách, số ↔ chữ. Kiểu Übungsbuch: bảng chia động từ đủ 6 ngôi, nối hai cột, điền đoạn văn từ hộp từ dùng chung, xếp từ vào nhóm (der/die/das, Arbeitstag/Wochenende…), sắp xếp các dòng hội thoại, đọc hiểu richtig/falsch kèm lời sửa, điền đuôi động từ, điền nguyên âm (`M＿NSCH`), chọn dấu câu (`.` hay `?`), Wortschlange (tách từ), Wortsuche (tìm từ trong bảng chữ), viết tự do (đề + checklist trong mục `writes` của YAML). Các dạng ghép/tìm lỗi/điền từ/đuôi động từ/nguyên âm/dấu câu/xếp nhóm mạo từ/Wortschlange/Wortsuche/bảng chia được sinh tự động từ từ vựng, câu mẫu và bảng chia động từ, không cần viết thêm nội dung. |
| Chấm điểm | So khớp chuẩn hóa (ä/ö/ü/ß ≡ ae/oe/ue/ss, bỏ dấu câu). Bài nhiều ô (nối cột, hộp từ, xếp nhóm, bảng chia) chấm cả bộ nhưng ghi log từng ô (id `kind:key#ô`): sai thì hỏi lại chỉ các ô sai (hộp từ và bảng chia hiện sẵn đáp án các ô đã đúng), và ở bộ nối cột/xếp nhóm quá 6 ô thì ô hay sai được chọn nhiều hơn; Wortschlange/Wortsuche chấm theo tập từ, không theo thứ tự. Bài viết tự do: đạt khi đủ số từ, mọi mục checklist (regex trong YAML, ví dụ `mit dem Bus`, `um … Uhr`) và không còn lỗi LanguageTool (chính tả, viết hoa, một số lỗi ngữ pháp); mỗi mục checklist và phần LanguageTool được log riêng (id `write:tiêu đề#ô`). Nhận nhiều đáp án: thứ tự câu có "am Tag", từ đồng nghĩa, số đếm tách bằng `-`. Câu sai hiện chữ sai tô đỏ. |
| Chọn câu | Không chia cố định theo dạng bài. Chọn theo tag yếu, độ phủ (tag/chủ đề chưa kiểm tra), rồi câu từng sai. Câu chưa từng làm được ưu tiên và xếp lên đầu lượt. Câu sai được hỏi lại một lần trong lượt. |
| Số đếm | Chọn số theo nhóm cỡ và theo thành phần hay sai (`zehn`, `siebzig`, `tausend`…). |
| Giao diện | [app.py](app.py) (Streamlit), 3 chế độ: **Luyện tập** (chọn dạng bài, chuỗi đúng liên tục, luyện lại câu sai, chỉ tag yếu), **Thẻ ghi nhớ** (lật thẻ, tự đánh giá, thẻ chưa nhớ quay lại cuối hàng), **Metrics** (kỹ năng, dạng bài, nhóm/phần hay sai trong bài nhiều ô, heatmap, xu hướng theo lượt). Phím tắt: Enter nộp/qua câu, 1–9 chọn đáp án; nút ä/ö/ü/ß. Log qua [db.py](db.py). |

### Giới hạn được nêu rõ

- Nghĩa tiếng Việt trong các file `*_netzwerk_*.yaml` do AI dịch từ danh sách từ của sách, chưa được người bản ngữ kiểm tra.
- Đáp án bài tập khi sách không kèm lời giải lấy theo kiến thức ngữ pháp A1, có thể sai sót.
- Nội dung mới chỉ gồm Lektion 1–4.
- Các đoạn đọc hiểu (`reads`) viết lại theo đáp án Übungsbuch, không phải nguyên văn Kursbuch. Chưa có Kreuzworträtsel; Wortsuche chỉ đặt từ ngang hoặc dọc.
- Bài viết tự do: LanguageTool bỏ sót nhiều lỗi của người mới học (ví dụ `mit der Bus`, `in der Berlin` không bị báo), nên ngữ pháp mục tiêu dựa vào checklist regex; checklist chỉ kiểm tra có/không có mẫu câu, không hiểu nghĩa. Từ viết hoa giữa câu không có trong từ điển được coi là tên riêng và bỏ qua. Lần chấm đầu chậm vài giây vì khởi động Java. Chưa có bài dựa trên tranh/bản đồ/âm thanh.
- Chưa có spaced repetition theo lịch; ưu tiên điểm yếu dựa trên tỉ lệ sai gần đây, độ phủ và lịch sử từng câu.
- Game: tiến độ lưu trong trình duyệt của từng thiết bị (không đồng bộ, không dùng chung `data.db`); bài viết chỉ kiểm tra mẫu câu, không kiểm tra ngữ pháp; giọng đọc tùy thiết bị, máy không có giọng tiếng Đức thì bài nghe không dùng được. Mật khẩu trên web không che mã nguồn và YAML trên GitHub.
- Phím tắt dùng đoạn JS nhúng vào trang; chưa kiểm thử trên mọi trình duyệt.
- Với bài nhiều ô, "Lần thử" trong Metrics đếm theo ô. Hộp từ và bảng chia luôn hiện đủ ô nên việc ưu tiên ô hay sai chỉ thể hiện ở câu hỏi lại và ở tỉ lệ sai chung của câu.
- Chưa có bài nghe/nói. Câu sai trật tự và câu sai chia động từ được sinh tự động, nên hiếm khi một phương án sai vẫn đúng ngữ pháp; nếu gặp thì sửa trong `content/`.
- Bài "chọn từ khác nhóm" chỉ dùng các chủ đề rõ nghĩa (nước, ngôn ngữ, tháng/mùa, thứ, màu, số, nghề, giao thông, sở thích).

---

## Cách hoạt động

1. `core.load()` đọc và kiểm tra toàn bộ YAML trong `content/`.
2. `core.pick()` chọn tag, chủ đề rồi câu theo điểm yếu và độ phủ; `core.weighted_numbers()` chọn số đếm.
3. `core.make_question()` dựng câu hỏi; `core.grade()` chấm.
4. `db.log()` ghi kết quả; thống kê điểm yếu đọc lại từ `data.db`.
5. Game: `game/build_data.py` đổi YAML thành `data.js`; `game/game/index.html` chọn câu theo tỉ lệ sai gần đây của tag và lịch sử từng câu, lưu bằng `localStorage`.

## Cấu trúc repository

```
app.py            # giao diện Streamlit
core.py           # nạp nội dung, sinh câu hỏi, chấm điểm, chọn điểm yếu
db.py             # SQLite log
test_core.py      # test bằng assert
content/          # YAML theo Lektion
game/             # game "Meine Stadt": build_data.py, game/index.html, ga.json
requirements.txt
```

## Giấy phép

Chưa chọn license. Nội dung lấy từ giáo trình Netzwerk neu A1 chỉ dùng để học cá nhân; không phân phối lại tài liệu gốc.

---

<div align="center"><sub>Viel Erfolg beim Lernen!</sub></div>
