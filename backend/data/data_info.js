/* For each row data in vectorstore */
data = {
    'content': 'content of the data',
    'location': 'location of the data',
    'source': 'source of the data',
    'type': 'type of the data', /* attraction, restaurant, food, hotel, coach, flight */
    'raw': 'raw data' /* differ by type */,
    'link': 'link of the data' /* only for hotels */
}

if (data['type'] == 'restaurant') {
    data['raw'] = {
        'name': 'name of the restaurant',
        'address': 'address of the restaurant',
        'time': 'time of the restaurant',
        'price': 'price of the restaurant'
    }
} else if (data['type'] == 'hotel') {
    data['raw'] = {
        'hotel_names': 'hotel names',
        'location': 'location of the hotel',
        'price': 'price of the hotel',
        'score_hotels': 'score of the hotel',
        'number_rating': 'number of rating of the hotel',
        'star_number': 'star number of the hotel',
        'received_time': 'received time of the hotel',
        'giveback_time': 'giveback time of the hotel',
        'description': 'description of the hotel',
        'hotel_link': 'link of the hotel',
        'place': 'place of the hotel',
        'id': 'id of the hotel'
    }
} else if (data['type'] == 'coach') {
    data['raw'] = {
        'brand': 'brand of the coach',
        'price': 'price of the coach',
        'number_of_seat': 'number of seat of the coach',
        'start_time': 'start time of the coach',
        'start_day': 'start day of the coach',
        'end_day': 'end day of the coach',
        'end_time': 'end time of the coach',
        'trip_time': 'trip time of the coach',
        'take_place': 'take place of the coach',
        'destination': 'destination of the coach',
        'location': 'location of the coach',
        'id': 'id of the coach'
    }
} else if (data['type'] == 'flight') {
    data['raw'] = {
        'brand': 'brand of the flight',
        'price': 'price of the flight',
        'start_time': 'start time of the flight',
        'start_day': 'start day of the flight',
        'end_day': 'end day of the flight',
        'end_time': 'end time of the flight',
        'trip_time': 'trip time of the flight',
        'take_place': 'take place of the flight',
        'destination': 'destination of the flight',
        'trip_to': 'trip to of the flight',
        'id': 'id of the flight'
    }
} else if (data['type'] == 'attraction') {
    data['raw'] = {
        'name': 'name of the attraction',
        'description': 'description of the attraction',
        'tag': 'tag of the attraction' /* Di tích lịch sử, Di tích tôn giáo, Núi/Đồi, Hồ/Đầm, Động/Hang, Vườn quốc gia, Khu du lịch sinh thái, Công viên, Chợ, Lễ hội, Công trình đặc biệt */
    }
}