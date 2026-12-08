# daily_crawling_news

Mỗi 6 giờ (khoảng 06:47, 12:47, 18:47, 00:47 giờ Việt Nam), bot đọc RSS 7 giờ qua, tóm tắt bằng Gemini
theo bốn mục Thế giới, Kinh tế, Công nghệ, An ninh mạng và gửi vào Telegram.
GitHub có thể chạy lịch trễ hơn vài phút hoặc lâu hơn khi đông tải.

## Cài đặt

1. Dùng repo này (nên để ở chế độ private).
2. Kiểm tra repo đã có đủ code và thư mục `.github`.
3. Vào **Settings → Secrets and variables → Actions → New repository secret**,
   thêm `GEMINI_API_KEY` (lấy trong Google AI Studio).
4. Vào **Actions → Ban tin → Run workflow**, mở log để đọc bản tin.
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
| Chưa có Telegram | In bản tin ra log, không lưu lịch sử |
| Một vài nguồn RSS lỗi | Bỏ qua, ghi lỗi ra log |
| Gemini quá tải (429/503) | Chờ rồi thử lại, sau đó chuyển mô hình khác |
| Gemini trả lời sai định dạng | Gửi lại lỗi cho Gemini sửa một lần |
| Không có key Gemini, hoặc mọi mô hình lỗi | Gửi tiêu đề gốc kèm link, báo lỗi |
| Telegram báo 429 hoặc lỗi máy chủ | Chờ rồi thử lại tối đa 3 lần |
| Một người nhận lỗi | Vẫn gửi cho người khác, báo lỗi, workflow báo thất bại |
| Không có tin mới so với lần trước | Không gửi gì, không coi là lỗi |
| Không đọc được nguồn nào | Báo lỗi, workflow báo thất bại |

Sửa nguồn tin ở `FEEDS`, mô hình ở `MODELS` trong `news_bot.py`.

## Kiểm tra

    python3 -m unittest -v
