# QUY TẮC BẮT BUỘC CHO AI (ĐỒ ÁN NĂNG LỰC SỐ - MAVEN TOYS)

## CỔNG KIỂM SOÁT TRƯỚC KHI SOẠN NỘI DUNG BÁO CÁO (PRE-WRITING GATE)

Áp dụng cho MỌI nội dung người dùng sẽ đưa vào báo cáo: Tình huống, Mục tiêu, Giải quyết, Nhận xét, tên hình/bảng, các mục Chương 1 - 4, phụ lục, tóm tắt.

**Thứ tự bắt buộc, không được bỏ bước:**

1. **ĐỌC:** Dùng `read_file` đọc [SKILL.md của quy-chuan-soan-thao-bao-cao](.agents/skills/quy-chuan-soan-thao-bao-cao/SKILL.md) (ít nhất Mục 5 và Mục 6) trong chính lượt trả lời đó, trước khi viết chữ nào của nội dung. Không dựa vào trí nhớ.
2. **KIỂM CHỨNG SỐ LIỆU:** Mọi con số phải lấy từ Mục 5 của quy chuẩn hoặc được tính trực tiếp từ dữ liệu trong chính lượt đó. Không ước đoán.
3. **SOẠN:** Viết bản nháp.
4. **TỰ RÀ SOÁT:** Đối chiếu bản nháp với danh sách dưới đây, sửa hết lỗi rồi mới gửi.
5. **XÁC NHẬN:** Kết thúc câu trả lời bằng đúng một dòng: `Đã đối chiếu quy chuẩn: [liệt kê các mục đã rà, ví dụ 6.2.1, 6.2.16, 6.2.17]`. Thiếu dòng này nghĩa là chưa tuân thủ cổng.

### Danh sách rà soát nhanh (các lỗi đã từng tái phạm)

- Không dùng dấu gạch ngang dài (`—`, `–`) trong nội dung đưa vào báo cáo.
- Đơn vị tiền tệ chỉ ghi `USD` sau con số, tuyệt đối không có ký hiệu `$` đi kèm.
- Nội dung dán vào Word: không bọc dấu backtick quanh tên sản phẩm, danh mục, địa điểm, con số. Trình bày thành khối văn bản thuần, không gạch đầu dòng trong phần Nhận xét.
- Mục Tình huống và Mục tiêu: viết bằng ngôn ngữ nghiệp vụ tự nhiên, không chú thích tên cột kỹ thuật trong ngoặc. Tên cột chỉ xuất hiện ở mục Giải quyết.
- Mục Giải quyết (áp dụng cho mọi tình huống toàn đồ án): trình bày cô đọng bằng gạch đầu dòng `-` theo chuỗi đường dẫn thao tác nối mũi tên `→`, không viết văn xuôi dài dòng, không bọc backtick.
- Từ cấm: tuyệt đối, vượt trội, áp đảo, bỏ xa, bùng nổ, tăng vọt, cú bật, kỷ lục, nghịch lý, thảm họa, gần như hoàn toàn và các từ tương tự. Không gán nhãn ngữ cảnh không có trong dữ liệu (mùa xuân hè, thị hiếu, khách rời bỏ, chi phí thuê, diện tích).
- Nhận xét phải giải thích nguyên nhân (tại sao), không chỉ mô tả tăng giảm; không đọc lại bảng số liệu bằng chữ; chỉ nhận xét trong phạm vi công cụ đang dùng; không đưa giải pháp lặp với tình huống trước.
- So sánh hơn kém phải kèm số liệu đối chứng ngay trong câu. Tỷ lệ phải rõ tử số và mẫu số.
- Độ dài Nhận xét 120 - 180 từ. Dấu phẩy ngăn hàng nghìn, dấu chấm thập phân.
- Không nhầm khái niệm: Excel/Power BI là phân tích mô tả, Python ML mới là dự báo.
- Từ viết tắt: lần đầu viết đầy đủ kèm ngoặc, từ lần sau chỉ dùng viết tắt.

Nếu người dùng chỉ đạo một quy tắc mới trong lúc làm việc, ghi ngay vào quy chuẩn rồi mới tiếp tục.

---

## TỰ ĐỘNG GHI NHẬT KÝ LÀM VIỆC LIÊN TỤC (CONTINUOUS WORKLOG)

Áp dụng cho MỌI phiên làm việc để không mất dấu tiến độ nếu hết quota giữa chừng hoặc dừng chat đột ngột:

1. **Đầu phiên:** Đọc `nhật ký làm việc.md` (Header + 3-5 phiên gần nhất) để khôi phục ngữ cảnh.
2. **Trong phiên (Zero-Prompt Auto-Save):** Ngay trong **cùng lượt** hoàn thành bất kỳ việc nào sau đây, AI **bắt buộc tự động cập nhật `nhật ký làm việc.md`** mà KHÔNG chờ người dùng nhắc:
   - Tạo, chỉnh sửa hoặc biên dịch tệp (`.py`, `.qmd`, `.html`, `.docx`, `.xlsx`, `.pbix`, `.md`).
   - Chốt kế hoạch, thiết kế kiến trúc (Data Model, DAX, ML) hoặc trích xuất số liệu phân tích mới.
   - Hoàn thiện một tiểu mục nội dung báo cáo.
3. **Cách ghi (1 Phiên = 1 Khối Sống):** Lượt đầu tiên có kết quả của phiên sẽ tạo khối mới ngay dưới `---` đầu tiên; các lượt sau trong cùng phiên sẽ cập nhật nối thêm vào chính khối đó (cập nhật giờ kết thúc trên tiêu đề dạng `[YYYY-MM-DD HH:MM -> HH:MM]`, bổ sung nội dung hoàn thành, P-D-M-V và bước tiếp theo).
4. **Xác nhận:** Cuối lượt có ghi nhật ký, thêm dòng: `📝 Đã tự động cập nhật tiến trình vào nhật ký làm việc.md.`
