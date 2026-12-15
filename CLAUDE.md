# lerne-Deutsch

- Khi thêm, đổi hoặc bỏ tính năng (dạng bài, cách chọn câu, chấm điểm, giao diện, cài đặt/chạy), cập nhật `README.md` trong cùng lượt làm: bảng "Dự án làm gì", "Giới hạn được nêu rõ", "Cách hoạt động", "Cấu trúc repository". Giữ cấu trúc và giọng văn hiện có; chỉ ghi điều có thật trong code.
- Sửa nội dung YAML thuần (thêm từ/câu) thì không cần sửa README.
- Chạy `python test_core.py` trước khi báo xong; không commit/push khi chưa được yêu cầu.
- Khi người dùng yêu cầu commit và/hoặc push: trước hết rà `git diff` và cập nhật `README.md` cho khớp các thay đổi (bỏ qua nếu chỉ sửa YAML thuần), chạy `python test_core.py`, rồi commit README cùng các thay đổi trong một commit và push nếu được yêu cầu.
- Nguồn nội dung bài học là vault Obsidian: `C:\Users\ThinkPad\Obsidian\obsidian-git-sync\01 - Sources\Courses\German A1` (nhật ký từng buổi ở `Nhật ký lớp T126\Buổi NN (...).md`, `Tổng hợp.md`, tài liệu ở `Tài liệu\`). Khi hỏi "đã cover buổi N chưa", thêm/cập nhật nội dung buổi N, hoặc đối chiếu kiến thức: tự đọc file buổi đó trong vault, so với `content/*.yaml`, không hỏi lại người dùng nội dung buổi. Nội dung buổi lẻ gộp thẳng vào `content/lNN_netzwerk_kN.yaml` (mục `# --- Buổi … ---` ở đầu mỗi section), không tạo file riêng theo buổi. Vault chỉ đọc, không sửa.
