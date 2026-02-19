# Travel Chatbot

Một chatbot du lịch thông minh sử dụng LangChain và Gemini AI để cung cấp thông tin du lịch, thời tiết và lên kế hoạch cho chuyến đi.

<img src="images/HN.png">
<img src="images/DN.png">

## Tính năng

- **Tìm kiếm thông tin du lịch**: Sử dụng FAISS vectorstore để tìm kiếm ngữ nghĩa trên dữ liệu hỗn hợp:
  - Địa điểm du lịch, ẩm thực, lịch sử (`travel_data.jsonl`).
  - Khách sạn, vé máy bay, xe khách (scraped từ Traveloka).
  - Nhà hàng/quán ăn (scraped từ ShopeeFood).
- **Thông tin thời tiết (Real-time)**: Lấy thông tin thời tiết hiện tại và dự báo ngắn hạn (3 ngày) từ WeatherAPI.
- **Gợi ý sự kiện (Real-time)**: Tìm kiếm sự kiện/show đang bán vé trên Ticketbox qua API.
- **Tìm kiếm web (Fallback)**: Tìm kiếm thông tin mới nhất từ internet với Tavily (khi dữ liệu nội bộ không đủ).
- **Lập kế hoạch du lịch thông minh**: Hệ thống Multi-Agent tự động chia nhỏ yêu cầu, thực thi song song và tổng hợp kế hoạch chi tiết.
  - **Planner**: Phân tích yêu cầu và lập danh sách task.
  - **Orchestrator**: Quản lý quy trình, tự động sửa lỗi (Self-correction) nếu kết quả chưa đạt.
  - **Responder**: Thực thi các task bằng công cụ phù hợp.
  - **Synthesizer**: Tổng hợp câu trả lời cuối cùng.
- **Giao diện web**: Frontend hiện đại với React + Tailwind.

## Yêu cầu hệ thống

- Python 3.8+ (Khuyến nghị 3.10+)
- Node.js 16+ (cho frontend)
- RAM: tối thiểu 4GB (khuyến nghị 8GB)

## Cài đặt

### 1. Clone repository

```bash
git clone https://github.com/kiennkt05/travel_agent.git
cd travel_agent
```

### 2. Tạo virtual environment

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate
```

### 3. Cài dependencies

```bash
pip install -r requirements.txt
```

### 4. Cấu hình environment variables

Tạo file `.env` dựa trên `.env.example`:

```bash
cp .env.example .env
```

Điền các API Key cần thiết:

```bash
# Groq API (LLM)
GROQ_API_KEY=<your_groq_api_key>

# Weather API (Thời tiết)
WEATHERAPI_KEY=<your_weather_api_key>

# Tavily Search API (Tìm kiếm Web)
TAVILY_API_KEY=<your_tavily_api_key>

# MongoDB Atlas hoặc Local
MONGO_URL=mongodb://localhost:27017/chat_database
```

### 5. Chuẩn bị dữ liệu và Model

Chạy script `preload_models` để:
1. Tải model embedding tiếng Việt (`VoVanPhuc/sup-SimCSE-VietNamese-phobert-base`).
2. Gộp dữ liệu scraped (Traveloka, ShopeeFood) vào corpus.
3. Xây dựng FAISS vectorstore.

```bash
python -m backend.scripts.preload_models
```

### 6. Cập nhật dữ liệu Scraped (Tùy chọn)

Nếu muốn làm mới dữ liệu từ Traveloka/ShopeeFood (cần Selenium + WebDriver):

- **Traveloka**: `python -m backend.scripts.run_traveloka_scrapers`
- **ShopeeFood**: `python -m backend.scripts.run_shopeefood_scraper`

Sau đó chạy lại `preload_models` để cập nhật vectorstore.

## Chạy ứng dụng

### 1. Backend (FastAPI)

```bash
uvicorn backend.server:app --port 5001 --reload
```

### 2. Frontend (React)

Mở terminal mới:

```bash
cd frontend
npm install
npm run dev
```

Truy cập `http://localhost:5173` để sử dụng.
