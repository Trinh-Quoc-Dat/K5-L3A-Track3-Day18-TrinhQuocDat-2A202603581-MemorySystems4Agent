# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ tên: Trịnh Quốc Đạt; MSSV: 2A202603581.
- Repo: https://github.com/Trinh-Quoc-Dat/K5-L34-Track3-DAY18-TrinhQuocDat-2A202603581-MemorySystems4Agent
- Commit của code đã chạy: **chưa tạo được**. Môi trường hiện tại từ chối ghi `.git/index.lock`; thao tác tải code lên repo qua kết nối GitHub cũng bị kiểm duyệt tự động từ chối. Bảng và log bên dưới là kết quả của bản làm việc cục bộ, chưa phải bằng chứng của một commit trên GitHub.
- Môi trường kiểm tra: Windows, Python 3.11.9; dùng interpreter của venv Lab11 đã có pytest 9.2.0 vì môi trường hiện tại không truy cập được PyPI để cài dependency theo `requirements.txt` (pytest 8.4.2). Core không gọi mạng hoặc API.
- Từ root: `python lab/tools/check_frozen.py`; `python lab/tools/test_lab.py lab/tests/autograder -q`; `python lab/tools/test_lab.py lab/tests/student -q`; `python lab/src/benchmark.py`; `python lab/tools/test_lab.py -q`. Thay `python` bằng interpreter có pytest nếu cần. Log ở `lab/results/`.

## Thiết kế CP1–CP3

`BaselineAgent` giữ danh sách user/assistant message trong RAM theo `thread_id`, tính toàn bộ lịch sử cũ vào prompt mỗi lượt. Thread mới không có fact từ thread trước và không tạo hồ sơ. `AdvancedAgent` giữ recent messages và summary trong `CompactMemoryManager` theo thread, đồng thời ghi các fact bền vững vào `state_dir/profiles/<user_id>/User.md`. Instance mới cùng `state_dir` đọc lại profile của đúng user.

`estimate_tokens` trả 0 cho chuỗi rỗng, còn chuỗi có nội dung dùng `ceil(số ký tự sau strip / 4)`; cả hai agent dùng cùng hàm. Hồ sơ Markdown có các khóa tên, nơi ở, nghề, style, mối quan tâm, đồ uống, món ăn, thú cưng. `upsert` ghi lại theo khóa nên correction thay giá trị cũ, không nối cả hai. ID chỉ nhận chữ/số/`_`/`-`, kiểm tra đường dẫn resolve nằm trong root; `edit_text` thay đúng một lần.

Extractor chỉ xử lý phát biểu có tín hiệu tương ứng, bỏ câu hỏi, câu đùa và địa điểm đi họp; correction ưu tiên giá trị mới có khẳng định tích cực. Heuristic này không hiểu mọi cách diễn đạt. Khi vượt ngưỡng token, manager chuyển phần cũ sang summary ngắn, giữ chính xác `keep_messages` gần nhất và kế thừa fact summary cũ theo nhãn. Counter tăng chỉ khi có message cũ chuyển đi. Summary là nhớ theo thread, còn `User.md` là nhớ qua instance.

## Hai bảng benchmark CP4

Các bảng sau được sao từ `lab/results/benchmark.txt` của bản code cục bộ. Standard gồm 10 conversations, 101 training turns, 14 recall questions; Stress gồm 1 conversation, 16 training turns, 3 recall questions.

### Standard

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2779 | 12644 | 0.000 | 1.00 | 0 | 0 |
| Advanced | 2880 | 18376 | 1.000 | 5.00 | 255 | 0 |

### Long-context stress

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2649 | 21967 | 0.000 | 1.00 | 0 | 0 |
| Advanced | 2691 | 7739 | 1.000 | 5.00 | 198 | 7 |

Với từng câu recall, chuẩn hóa NFC và `casefold`, chấm 1 nếu đủ tất cả chuỗi kỳ vọng, 0,5 nếu có một phần, 0 nếu không có hoặc danh sách rỗng. **Quality heuristic**: câu rỗng = 0; câu không rỗng = `min(5, 1 + 4 × recall_points)`. Vì vậy nó chủ yếu diễn đạt lại độ khớp chuỗi; 5/5 không xác nhận câu văn tự nhiên hay đúng ngữ nghĩa. Chuỗi kỳ vọng chỉ có trong hàm chấm, không đưa vào agent.

`Agent tokens only` cộng token user + assistant một lần cho mọi training và recall turn. `Prompt tokens processed` cộng ở từng lượt phần context thực dùng: Baseline là lịch sử trong thread gồm user hiện tại; Advanced là profile + summary + recent gồm user hiện tại. Không tính message hiện tại hai lần; không tính assistant response chưa được tạo vào prompt lượt đó. Memory growth là tổng byte profile cuối trừ đầu của các user; compaction cộng toàn bộ training và recall threads. Mỗi câu recall có thread mới riêng ngay sau conversation tương ứng. Mỗi agent và suite chạy với `TemporaryDirectory` mới. Hai lần benchmark liên tiếp có output giống nhau (`benchmark.txt`, `benchmark-repeat.txt`).

## Phân tích và test CP5

Baseline đạt recall 0 ở thread mới theo thiết kế; Advanced đọc `User.md` sau khi khởi tạo lại. Ở Standard, prompt Advanced cao hơn Baseline 5.732 token ước lượng (18.376 so với 12.644), do nạp profile lặp lại trong những thread ngắn mà không compact. Ở Stress, 7 lần compact làm prompt Advanced thấp hơn 14.228 token, tức khoảng 64,8% so với Baseline. Agent tokens only của Advanced hơi cao hơn vì phản hồi nêu fact đầy đủ hơn; đó không phải chi phí prompt tích lũy.

Profile tăng 255 byte ở Standard và 198 byte ở Stress, trong khi Baseline tăng 0. Schema cố định giữ kích thước tương đối nhỏ nhưng vẫn có thể giữ fact sai; ghi đè một giá trị đúng bằng câu diễn đạt mơ hồ là rủi ro. Summary bị giới hạn độ dài có thể mất ghi chú cũ hoặc hiểu sai correction. Regex không thay thế được suy luận ngữ nghĩa của LLM; test so chuỗi có thể thưởng câu chứa đồng thời fact đúng và fact cũ sai. Test correction kiểm tra riêng rằng câu trả lời không nhắc nghề/nơi ở cũ.

Bốn test cá nhân kiểm tra CRUD + edit một lần + tách user; compact nhiều lần vẫn giữ tên cũ và hai message gần nhất; recall Advanced sau instance mới trong khi Baseline quên; và prompt load trên thread dài. Các câu `Lan Anh`, `Ngọc An` trong test cá nhân không dùng user của dataset benchmark. Log: `lab/results/pytest-core.txt` (27 pass), `pytest-student.txt` (4 pass); toàn suite 51 pass; FROZEN 39/39. Trong lần chạy đầu, extractor đã ghi câu hỏi đồ uống thành “gì” và nghề cũ ghi đè nghề mới, khiến Standard recall 0,893. Tôi chặn giá trị nghi vấn và chọn nghề được khẳng định sau correction; chạy lại đạt 1,000. Stress ban đầu không nhận tên trước dấu phẩy; chỉnh tách tên rồi đạt 1,000.

## Bonus và tự đánh giá

Không làm B1 confidence threshold, B2 memory decay, B3 live mode: **0/10 bonus**. Các field có cấu trúc phục vụ phần bắt buộc, không tự cộng bonus. Tự đối chiếu C1–C10: 5 + 10 + 13 + 10 + 15 + 8 + 8 + 10 + 5 + 10 = **94/100**, để dư điểm ở summary, độ bao phủ cách nói và quality heuristic. Điểm thực tế do TA quyết định sau khi đọc code và vấn đáp.

## AI, nguồn tham khảo và khó khăn

Sử dụng ChatGPT Codex để đọc yêu cầu, triển khai code, chẩn đoán test, chạy benchmark và soạn báo cáo. Tham khảo README, `docs/RULES.md`, `CHECKPOINTS.md`, `contracts.md`, `RUBRIC.md`, `SUBMISSION.md`, helper `vi_text.py` và test cố định của đề; không dùng lời giải bên ngoài. Các kết quả trong báo cáo được đối chiếu bằng test và hai lượt chạy benchmark cục bộ, không phải phép đo LLM thật hay hóa đơn API. Khó khăn môi trường: PyPI không phân giải DNS; interpreter hiện tại thiếu pytest, nên dùng venv Python 3.11 có sẵn. Việc commit/push còn bị chặn như đã ghi ở đầu báo cáo; cần nộp repo sau khi quyền ghi được mở và tự nộp link LMS.
