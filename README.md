# daily_crawling_news

Mỗi ngày 3 lần (khoảng 07:10, 14:10, 19:10 giờ Việt Nam), bot đọc RSS 13 giờ qua, tóm tắt bằng Gemini
theo bốn mục Thế giới, Kinh tế, Công nghệ, An ninh mạng và gửi vào Telegram.

## Cách bot làm một bản tin

1. Tải song song 32 nguồn RSS, bỏ video, podcast, tường thuật trực tiếp.
2. Bỏ tin đã gửi trong 14 ngày. Tin trùng giữa các báo được gộp lại và đếm
   số báo cùng đưa: tin nhiều báo đưa được ưu tiên.
3. Lượt 1: Gemini đọc tiêu đề và mô tả, chọn tối đa 5 sự kiện mỗi mục.
4. Bot tải bài gốc của các sự kiện đã chọn (khoảng 1.200 ký tự mỗi bài; báo
   chặn hoặc thu phí thì thử báo khác cùng đưa tin).
5. Lượt 2: Gemini viết lại từng ý theo bài gốc, sửa chi tiết sai. Lượt này lỗi
   thì giữ bản của lượt 1.
6. Gửi Telegram: mỗi mục nằm trong khối thu gọn (chạm để mở), mỗi ý có tối
   đa 3 link báo và "+n báo" nếu nhiều hơn; dòng cuối ghi mô hình đã dùng.
GitHub có thể chạy lịch trễ hơn vài phút hoặc lâu hơn khi đông tải.

## Cài đặt

1. Dùng repo này. Repo public thì GitHub Actions miễn phí; private thì mỗi lần
   chạy tốn khoảng 1 phút trong 2.000 phút miễn phí mỗi tháng.
2. Kiểm tra repo đã có đủ code và thư mục `.github`.
3. Vào **Settings → Secrets and variables → Actions → New repository secret**,
   thêm `GEMINI_API_KEY` (lấy trong Google AI Studio).
4. Vào **Actions → Ban tin → Run workflow**, bỏ chọn "Gui Telegram that" để
   chạy thử; bản tin hiện ở trang kết quả của lần chạy.
5. Khi bản tin đã ổn: tạo bot qua @BotFather, nhắn cho bot một tin bất kỳ,
   rồi thêm hai secret `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHAT_ID`.
   `chat_id` nằm trong kết quả của `https://api.telegram.org/bot<TOKEN>/getUpdates`
   (tự mở trên máy của bạn, không gửi URL này cho ai).

Không dán token hay API key vào code hoặc khung chat.

## Gửi cho nhiều tài khoản

- Mỗi người phải mở bot và bấm **Start** trước, vì bot Telegram không thể tự nhắn trước.
- Lấy `chat_id` của từng người từ `getUpdates`, rồi ghi vào secret `TELEGRAM_CHAT_ID`,
  cách nhau bằng dấu phẩy, ví dụ `111111,222222`.
- Cách khác: thêm bot vào một nhóm và dùng `chat_id` của nhóm (số âm).

## Chạy thử và đổi mô hình

**Actions → Ban tin → Run workflow** có hai ô:

- **Gui Telegram that**: bỏ chọn để chạy thử. Bot không gửi cho ai, không ghi
  lịch sử; bản tin hiện ở trang kết quả (Summary) và trong log.
- **models**: danh sách mô hình Gemini thử theo thứ tự, ví dụ
  `gemini-3.8-flash,gemini-3.5-flash`. Để trống thì dùng `MODELS` trong code.

Lần gửi thật nào bản tin cũng được lưu ở trang kết quả để xem lại.

## Mô hình Gemini

Thứ tự mặc định là `gemini-3.5-flash`, `gemini-3.1-flash-lite`, `gemini-3.8-flash`,
chọn theo lần đo trên GitHub ngày 08/12/2026 với gói miễn phí:

| Mô hình | Kết quả |
| --- | --- |
| gemini-3.5-flash | Trả lời đúng sau khoảng 40 giây |
| gemini-3.1-flash-lite | Trả lời sau 4 giây nhưng hay ghép nhầm tin, xếp sai mục |
| gemini-3.8-flash, gemini-3.5-flash-lite | Báo 503 "high demand" liên tục |
| gemini-3.6-flash, gemini-3.7-flash | Quá 90 giây chưa trả lời |

Gói miễn phí của Google hay quá tải, nên nếu sau này thấy log báo 503 thường
xuyên, chạy thử từng mô hình bằng ô **models** rồi sửa `MODELS`.

## Báo lỗi

Khi có sự cố (Gemini lỗi phải gửi tiêu đề gốc, từ 1/3 số nguồn trở lên lỗi,
gửi lỗi cho ai đó...), bot nhắn vào `TELEGRAM_ADMIN_CHAT_ID`. Không đặt secret
này thì báo vào `chat_id` đầu tiên trong `TELEGRAM_CHAT_ID`.

## Không gửi lại tin cũ

Sau mỗi lần gửi Telegram thành công, workflow lưu link và tiêu đề đã gửi vào
`sent_history.json` (giữ 14 ngày) và tự commit vào repo. Lần chạy sau bot bỏ những
tin đó và các bản gần giống ở báo khác. Commit đều đặn cũng giữ repo hoạt
động, để GitHub không tắt lịch chạy sau 60 ngày. Muốn gửi lại từ đầu thì xóa file này.

## Hành vi

| Tình huống | Bot làm gì |
| --- | --- |
| Chưa có Telegram, hoặc chạy thử | In bản tin ra log và trang kết quả, không lưu lịch sử |
| Bài video, podcast, tường thuật trực tiếp | Bỏ qua vì ít chữ để tóm tắt |
| Không tải được bài gốc, hoặc lượt 2 lỗi | Giữ ý của lượt 1 |
| Lượt 2 lỗi hoặc còn dưới 60 giây | Giữ ý của lượt 1 |
| Telegram không nhận khối thu gọn | Gửi lại dạng thường |
| Nguồn RSS báo 403, 5xx hoặc mất mạng | Tải lại tối đa 3 lần (chờ 5 rồi 10 giây), tổng không quá 1 phút; vẫn lỗi thì bỏ qua nguồn đó |
| Gemini quá tải (429/503), quá 90 giây hoặc mất mạng | Thử lại liên tục, chờ 5, 10, 20, 30 giây giữa các lần; mỗi vòng thử mô hình tốt nhất 2 lần rồi các mô hình khác |
| Gemini báo lỗi không tự hết (400, 403, 404, hết hạn mức cả ngày) | Bỏ mô hình đó, dùng mô hình khác |
| Sau 5 phút Gemini vẫn lỗi | Gửi tiêu đề gốc kèm link để bản tin vẫn đúng giờ, báo lỗi cho quản trị |
| Gemini trả lời sai định dạng | Gửi lại lỗi cho Gemini sửa một lần |
| Không có key Gemini, hoặc mọi mô hình lỗi | Gửi tiêu đề gốc kèm link, báo lỗi |
| Telegram báo 429 hoặc lỗi máy chủ | Chờ rồi thử lại tối đa 5 lần |
| Một người nhận lỗi | Vẫn gửi cho người khác, báo lỗi, workflow báo thất bại |
| Không có tin mới so với lần trước | Không gửi gì, không coi là lỗi |
| Không đọc được nguồn nào | Báo lỗi, workflow báo thất bại |

Sửa nguồn tin ở `FEEDS`, mô hình ở `MODELS` trong `news_bot.py`.

## Kiểm tra

    python3 -m unittest -v
