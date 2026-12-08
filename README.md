# daily_crawling_news

Mỗi sáng khoảng 06:47 (giờ Việt Nam), bot đọc RSS 24 giờ qua, tóm tắt bằng Gemini
theo bốn mục Thế giới, Kinh tế, Công nghệ, An ninh mạng và gửi vào Telegram.
GitHub có thể chạy lịch trễ hơn vài phút hoặc lâu hơn khi đông tải.

## Cài đặt

1. Dùng repo này (nên để ở chế độ private).
2. Kiểm tra repo đã có đủ code và thư mục `.github`.
3. Vào **Settings → Secrets and variables → Actions → New repository secret**,
   thêm `GEMINI_API_KEY` (lấy trong Google AI Studio).
4. Vào **Actions → Ban tin sang → Run workflow**, mở log để đọc bản tin.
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

## Hành vi

| Tình huống | Bot làm gì |
| --- | --- |
| Chưa có Telegram | In bản tin ra log |
| Không có key Gemini, hoặc cả ba mô hình lỗi | Gửi tiêu đề gốc kèm link |
| Một nguồn RSS lỗi | Bỏ qua, ghi lỗi ra log |
| Không lấy được tin nào, hoặc Telegram lỗi | Workflow báo thất bại |

Sửa nguồn tin ở `FEEDS`, mô hình ở `MODELS` trong `news_bot.py`.

## Kiểm tra

    python3 -m unittest -v
