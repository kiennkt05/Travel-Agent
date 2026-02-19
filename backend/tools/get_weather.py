from dotenv import load_dotenv

load_dotenv(override=True)
import os
import requests
from langchain_core.tools import tool
import re

weather_api_to_vietnamese = {
    "Vi Thanh": "Hậu Giang",
    "Nha Trang": "Khánh Hòa",
    "Rach Gia": "Kiên Giang",
    "Da Lat": "Lâm Đồng",
    "Tan An": "Long An",
    "Vinh": "Nghệ An",
    "Dong Hoi": "Quảng Bình",
    "Ha Long": "Quảng Ninh",
    "My Tho": "Tiền Giang",
    "An Giang": "An Giang",
    "Ba Ria-Vung Tau": "Bà Rịa - Vũng Tàu",
    "Bac Giang": "Bắc Giang",
    "Bac Kan": "Bắc Kạn",
    "Bac Lieu": "Bạc Liêu",
    "Bac Ninh": "Bắc Ninh",
    "Ben Tre": "Bến Tre",
    "Binh Dinh": "Bình Định",
    "Binh Duong": "Bình Dương",
    "Binh Phuoc": "Bình Phước",
    "Binh Thuan": "Bình Thuận",
    "Ca Mau": "Cà Mau",
    "Can Tho": "Cần Thơ",
    "Cao Bang": "Cao Bằng",
    "Da Nang": "Đà Nẵng",
    "Dak Lak": "Đắk Lắk",
    "Dak Nong": "Đắk Nông",
    "Dien Bien": "Điện Biên",
    "Dong Nai": "Đồng Nai",
    "Dong Thap": "Đồng Tháp",
    "Gia Lai": "Gia Lai",
    "Ha Giang": "Hà Giang",
    "Ha Nam": "Hà Nam",
    "Hanoi": "Hà Nội",
    "Ha Tinh": "Hà Tĩnh",
    "Hai Duong": "Hải Dương",
    "Hai Phong": "Hải Phòng",
    "Ho Chi Minh City": "TP. Hồ Chí Minh",
    "Hoa Binh": "Hòa Bình",
    "Hung Yen": "Hưng Yên",
    "Kon Tum": "Kon Tum",
    "Lai Chau": "Lai Châu",
    "Lang Son": "Lạng Sơn",
    "Lao Cai": "Lào Cai",
    "Nam Dinh": "Nam Định",
    "Ninh Binh": "Ninh Bình",
    "Ninh Thuan": "Ninh Thuận",
    "Phu Tho": "Phú Thọ",
    "Phu Yen": "Phú Yên",
    "Quang Nam": "Quảng Nam",
    "Quang Ngai": "Quảng Ngãi",
    "Quang Tri": "Quảng Trị",
    "Soc Trang": "Sóc Trăng",
    "Son La": "Sơn La",
    "Tay Ninh": "Tây Ninh",
    "Thai Binh": "Thái Bình",
    "Thai Nguyen": "Thái Nguyên",
    "Thanh Hoa": "Thanh Hóa",
    "Thua Thien-Hue": "Thừa Thiên Huế",
    "Tra Vinh": "Trà Vinh",
    "Tuyen Quang": "Tuyên Quang",
    "Vinh Long": "Vĩnh Long",
    "Vinh Phuc": "Vĩnh Phúc",
    "Yen Bai": "Yên Bái"
}

# Location normalization mapping for Vietnamese cities
LOCATION_NORMALIZATION = location_normalization_map = {
    "hanoi": "Hanoi", "ha noi": "Hanoi", "thudo": "Hanoi", "thu do": "Hanoi", "Hà Nội": "Hanoi", "hà nội": "Hanoi",
    "ho chi minh": "Ho Chi Minh City", "ho chi minh city": "Ho Chi Minh City", "Thành Phố Hồ Chí Minh": "Ho Chi Minh City", "thành phố hồ chí minh": "Ho Chi Minh City",
    "hcm": "Ho Chi Minh City", "hcmc": "Ho Chi Minh City", "saigon": "Ho Chi Minh City", "sai gon": "Ho Chi Minh City", "Sài Gòn": "Ho Chi Minh City", "sài gòn": "Ho Chi Minh City",
    "tp ho chi minh": "Ho Chi Minh City", "thanh pho ho chi minh": "Ho Chi Minh City", "Hồ Chí Minh": "Ho Chi Minh City", "hồ chí minh": "Ho Chi Minh City",
    "da nang": "Da Nang", "đà nẵng": "Da Nang", "danang": "Da Nang",
    "hai phong": "Hai Phong", "hải phòng": "Hai Phong",
    "can tho": "Can Tho", "cần thơ": "Can Tho",
    "hau giang": "Vi Thanh", "hậu giang": "Vi Thanh", "vi thanh": "Vi Thanh", "vị thanh": "Vi Thanh",
    "khanh hoa": "Nha Trang", "khánh hòa": "Nha Trang", "nha trang": "Nha Trang",
    "kien giang": "Rach Gia", "kiên giang": "Rach Gia", "rach gia": "Rach Gia", "rạch giá": "Rach Gia",
    "lam dong": "Da Lat", "lâm đồng": "Da Lat", "da lat": "Da Lat", "đà lạt": "Da Lat", "dalat": "Da Lat",
    "long an": "Tan An", "tan an": "Tan An", "tân an": "Tan An",
    "nghe an": "Vinh", "nghệ an": "Vinh", "vinh": "Vinh", "tp vinh": "Vinh",
    "quang binh": "Dong Hoi", "quảng bình": "Dong Hoi", "dong hoi": "Dong Hoi", "đồng hới": "Dong Hoi",
    "quang ninh": "Ha Long", "quảng ninh": "Ha Long", "ha long": "Ha Long", "hạ long": "Ha Long",
    "tien giang": "My Tho", "tiền giang": "My Tho", "my tho": "My Tho", "mỹ tho": "My Tho",
    "an giang": "An Giang", 
    "ba ria vung tau": "Ba Ria-Vung Tau", "bà rịa vũng tàu": "Ba Ria-Vung Tau", "vung tau": "Ba Ria-Vung Tau", # Handle missing hyphen
    "ba ria-vung tau": "Ba Ria-Vung Tau", "bà rịa - vũng tàu": "Ba Ria-Vung Tau",
    "bac giang": "Bac Giang", "bắc giang": "Bac Giang",
    "bac kan": "Bac Kan", "bắc kạn": "Bac Kan",
    "bac lieu": "Bac Lieu", "bạc liêu": "Bac Lieu",
    "bac ninh": "Bac Ninh", "bắc ninh": "Bac Ninh",
    "ben tre": "Ben Tre", "bến tre": "Ben Tre",
    "binh dinh": "Binh Dinh", "bình định": "Binh Dinh", "qui nhon": "Binh Dinh", "quy nhon": "Binh Dinh", # Optional City Map
    "binh duong": "Binh Duong", "bình dương": "Binh Duong",
    "binh phuoc": "Binh Phuoc", "bình phước": "Binh Phuoc",
    "binh thuan": "Binh Thuan", "bình thuận": "Binh Thuan", "phan thiet": "Binh Thuan",
    "ca mau": "Ca Mau", "cà mau": "Ca Mau",
    "cao bang": "Cao Bang", "cao bằng": "Cao Bang",
    "dak lak": "Dak Lak", "đắk lắk": "Dak Lak", "daklak": "Dak Lak", "buon ma thuot": "Dak Lak",
    "dak nong": "Dak Nong", "đắk nông": "Dak Nong", "daknong": "Dak Nong",
    "dien bien": "Dien Bien", "điện biên": "Dien Bien", "dien bien phu": "Dien Bien",
    "dong nai": "Dong Nai", "đồng nai": "Dong Nai", "bien hoa": "Dong Nai",
    "dong thap": "Dong Thap", "đồng tháp": "Dong Thap", "cao lanh": "Dong Thap",
    "gia lai": "Gia Lai", "pleiku": "Gia Lai",
    "ha giang": "Ha Giang", "hà giang": "Ha Giang",
    "ha nam": "Ha Nam", "hà nam": "Ha Nam", "phu ly": "Ha Nam",
    "ha tinh": "Ha Tinh", "hà tĩnh": "Ha Tinh",
    "hai duong": "Hai Duong", "hải dương": "Hai Duong",
    "hoa binh": "Hoa Binh", "hòa bình": "Hoa Binh",
    "hung yen": "Hung Yen", "hưng yên": "Hung Yen",
    "kon tum": "Kon Tum", "kontum": "Kon Tum",
    "lai chau": "Lai Chau", "lai châu": "Lai Chau",
    "lang son": "Lang Son", "lạng sơn": "Lang Son",
    "lao cai": "Lao Cai", "lào cai": "Lao Cai", "sapa": "Lao Cai", # Sapa is famous here
    "nam dinh": "Nam Dinh", "nam định": "Nam Dinh",
    "ninh binh": "Ninh Binh", "ninh bình": "Ninh Binh",
    "ninh thuan": "Ninh Thuan", "ninh thuận": "Ninh Thuan", "phan rang": "Ninh Thuan",
    "phu tho": "Phu Tho", "phú thọ": "Phu Tho", "viet tri": "Phu Tho",
    "phu yen": "Phu Yen", "phú yên": "Phu Yen", "tuy hoa": "Phu Yen",
    "quang nam": "Quang Nam", "quảng nam": "Quang Nam", "tam ky": "Quang Nam", "hoi an": "Quang Nam", "Hội An": "Quang Nam", "hội an": "Quang Nam",
    "quang ngai": "Quang Ngai", "quảng ngãi": "Quang Ngai",
    "quang tri": "Quang Tri", "quảng trị": "Quang Tri", "dong ha": "Quang Tri",
    "soc trang": "Soc Trang", "sóc trăng": "Soc Trang",
    "son la": "Son La", "sơn la": "Son La", "moc chau": "Son La", "Mộc Châu": "Son La", "mộc châu": "Son La",
    "tay ninh": "Tay Ninh", "tây ninh": "Tay Ninh",
    "thai binh": "Thai Binh", "thái bình": "Thai Binh",
    "thai nguyen": "Thai Nguyen", "thái nguyên": "Thai Nguyen",
    "thanh hoa": "Thanh Hoa", "thanh hóa": "Thanh Hoa",
    "thua thien hue": "Thua Thien-Hue", "thừa thiên huế": "Thua Thien-Hue", "hue": "Thua Thien-Hue", "huế": "Thua Thien-Hue", "Huế": "Thua Thien-Hue", "thừa thiên huế": "Thua Thien-Hue", "thừa thiên-huế": "Thua Thien-Hue",
    "tra vinh": "Tra Vinh", "trà vinh": "Tra Vinh",
    "tuyen quang": "Tuyen Quang", "tuyên quang": "Tuyen Quang",
    "vinh long": "Vinh Long", "vĩnh long": "Vinh Long",
    "vinh phuc": "Vinh Phuc", "vĩnh phúc": "Vinh Phuc",
    "yen bai": "Yen Bai", "yên bái": "Yen Bai"
}

def normalize_location(location: str) -> str:
    """Normalize Vietnamese location names for better API matching"""
    location_clean = location.lower().strip()
    return LOCATION_NORMALIZATION.get(location_clean, location_clean)

@tool("get_weather")
def get_weather(location: str, meta_data: dict = {}):
    """
    Lấy thông tin thời tiết hiện tại và dự báo tối đa 3 ngày cho một địa điểm.
    Returns:
        dict: Thông tin thời tiết hiện tại và danh sách dự báo theo ngày.
    """
    API_KEY = os.getenv("WEATHERAPI_KEY")
    if not API_KEY:
        return "API key cho WeatherAPI không được cấu hình. Vui lòng kiểm tra biến môi trường."

    # Giới hạn số ngày trong khoảng 1–3 (WeatherAPI free chỉ hỗ trợ 3 ngày)
    days = meta_data.get("days", 3)
    days = max(1, min(int(days), 3))

    location = normalize_location(location)
    
    # Sử dụng endpoint forecast để lấy được cả hiện tại + dự báo
    url = (
        f"http://api.weatherapi.com/v1/forecast.json"
        f"?key={API_KEY}&q={location}&days={days}&lang=vi"
    )

    try:
        print("=" * 50)
        print("Using weather tool (forecast)...")
        print(f"Location: {location}, Meta Data: {meta_data}")
        print("=" * 50)
        response = requests.get(url, timeout=5)
        response.raise_for_status()  # Raise exception for bad status codes
        data = response.json()

        if "error" in data:
            error_msg = data['error'].get('message', 'Không rõ lỗi.')
            print(f"ERROR from WeatherAPI: {error_msg}")
            return f"ERROR: Không lấy được thời tiết cho '{location}'. Chi tiết: {error_msg}"

        current = data.get("current")
        location_data = data.get("location", {})
        forecast_days = data.get("forecast", {}).get("forecastday", [])

        if not current:
            print("WARNING: No 'current' data in response")
            return f"ERROR: Dữ liệu thời tiết không đầy đủ cho '{location}'"

        returned_location = weather_api_to_vietnamese.get(location, location)

        result = {
            # Thông tin hiện tại
            "location": returned_location,
            "status": current["condition"]["text"],
            "temperature_c": current["temp_c"],
            "feels_like_c": current["feelslike_c"],
            "humidity": current["humidity"],
            "wind_kph": current["wind_kph"],
            "forecast_days": [
                {
                    "date": d["date"],
                    "status": d["day"]["condition"]["text"],
                    "max_temp_c": d["day"]["maxtemp_c"],
                    "min_temp_c": d["day"]["mintemp_c"],
                    "avg_temp_c": d["day"]["avgtemp_c"],
                    "daily_chance_of_rain": d["day"].get("daily_chance_of_rain"),
                }
                for d in forecast_days
            ],
        }

        # Return a human-friendly text summary so the agent can speak it directly
        summary_lines = [
            f"Thời tiết tại {result['location']}",
            f"- Hiện tại: {result['status']}, {result['temperature_c']}°C (cảm giác {result['feels_like_c']}°C), độ ẩm {result['humidity']}%, gió {result['wind_kph']} km/h.",
        ]
        if result["forecast_days"]:
            summary_lines.append("- Dự báo:")
            for fd in result["forecast_days"]:
                rain = fd.get("daily_chance_of_rain")
                rain_txt = f", mưa {rain}%" if rain is not None else ""
                summary_lines.append(
                    f"  • {fd['date']}: {fd['status']}, cao {fd['max_temp_c']}°C, thấp {fd['min_temp_c']}°C, trung bình {fd['avg_temp_c']}°C{rain_txt}."
                )
        # Note about forecast coverage (tool supports up to 3 days)
        summary_lines.append(
            f"Lưu ý: Công cụ có thể cung cấp tối đa 3 ngày dự báo. Hiện trả về {len(result['forecast_days'])} ngày theo yêu cầu."
        )

        summary_text = "\n".join(summary_lines)
        print(f"SUCCESS: Weather data retrieved for {result['location']}")
        return summary_text

    except requests.exceptions.RequestException as e:
        error_msg = f"Lỗi kết nối API thời tiết: {str(e)}"
        print(f"ERROR: {error_msg}")
        return f"ERROR: {error_msg}"
    except KeyError as e:
        error_msg = f"Dữ liệu thời tiết không đầy đủ: thiếu trường {str(e)}"
        print(f"ERROR: {error_msg}")
        return f"ERROR: {error_msg}"
    except Exception as e:
        error_msg = f"Lỗi không xác định khi gọi API thời tiết: {str(e)}"
        print(f"ERROR: {error_msg}")
        return f"ERROR: {error_msg}"


def main():
    # Ví dụ: lấy dự báo 3 ngày cho Tam Đảo
    result = get_weather.invoke({"location": "Tam Đảo", "days": 3})
    print(result)


if __name__ == "__main__":
    main()
