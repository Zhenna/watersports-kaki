// Blocks as the backend really sends them. WINDOW and NONE_GOOD were made by the backend's own code from the saved MET and NEA
// samples. LIVE is the block your local server returned at 17:28 on 8 December, pasted as it came.
export const WINDOW = {
 "available": true,
 "generated_at": "2026-12-09T09:10:00+08:00",
 "source": {
  "name": "MET Norway",
  "credit": "Weather data from MET Norway",
  "model_updated_at": null,
  "fetched_at": "2026-12-09T09:05:00+08:00"
 },
 "day": {
  "date": "2026-12-09",
  "start_hour": 9,
  "end_hour": 17,
  "first_hour": 9,
  "now_hour": 9.17,
  "hours": [
   {
    "hour": 9,
    "kn": 3.7,
    "from_deg": 315
   },
   {
    "hour": 10,
    "kn": 3.1,
    "from_deg": 328
   },
   {
    "hour": 11,
    "kn": 2.3,
    "from_deg": 165
   },
   {
    "hour": 12,
    "kn": 4.7,
    "from_deg": 129
   },
   {
    "hour": 13,
    "kn": 7.2,
    "from_deg": 175
   },
   {
    "hour": 14,
    "kn": 6.6,
    "from_deg": 162
   },
   {
    "hour": 15,
    "kn": 4.9,
    "from_deg": 88
   },
   {
    "hour": 16,
    "kn": 4.9,
    "from_deg": 64
   },
   {
    "hour": 17,
    "kn": 4.7,
    "from_deg": 99
   }
  ]
 },
 "window": {
  "start_hour": 9.5,
  "end_hour": 11.5,
  "start": "09:30",
  "end": "11:30",
  "avg_kn": 2.9,
  "max_kn": 3.5,
  "rating": {
   "band": "good",
   "label": "Good on average wind",
   "reason": null
  }
 },
 "window_reason": null,
 "preference": "low",
 "thunder": {
  "known": true,
  "slots": [
   {
    "slot": "AM",
    "start_hour": 6,
    "end_hour": 12,
    "text": "Thundery Showers",
    "thundery": true
   },
   {
    "slot": "PM",
    "start_hour": 12,
    "end_hour": 18,
    "text": "Thundery Showers",
    "thundery": true
   }
  ],
  "overlaps_window": true
 },
 "next_2_hours": {
  "area": "Pasir Ris",
  "area_km": 1.8,
  "text": "Cloudy",
  "thundery": false,
  "valid_from": "2026-12-08T16:30:00+08:00",
  "valid_to": "2026-12-08T18:30:00+08:00",
  "valid_text": "4.30 pm to 6.30 pm",
  "updated_at": "2026-12-08T16:36:39+08:00"
 },
 "model_vs_measured": {
  "model_kn": 3.6,
  "measured_kn": 7.0,
  "gap_kn": 3.4,
  "differs": true
 },
 "provisional_choices": {
  "window_hours": 2.0,
  "step_hours": 0.5,
  "first_hour": 9,
  "last_hour": 17,
  "last_start_hour": 15.0,
  "model_measured_gap_kn": 3.0,
  "preference_by_level": {
   "advanced": "high",
   "intermediate": "mid",
   "default": "low"
  },
  "thunder_overlap": "any overlap with a morning or afternoon NEA says is thundery"
 }
};
export const NONE_GOOD = {
 "available": true,
 "generated_at": "2026-12-09T10:30:00+08:00",
 "source": {
  "name": "MET Norway",
  "credit": "Weather data from MET Norway",
  "model_updated_at": null,
  "fetched_at": "2026-12-09T10:25:00+08:00"
 },
 "day": {
  "date": "2026-12-09",
  "start_hour": 9,
  "end_hour": 17,
  "first_hour": 9,
  "now_hour": 10.5,
  "hours": [
   {
    "hour": 9,
    "kn": 3.7,
    "from_deg": 315
   },
   {
    "hour": 10,
    "kn": 3.1,
    "from_deg": 328
   },
   {
    "hour": 11,
    "kn": 2.3,
    "from_deg": 165
   },
   {
    "hour": 12,
    "kn": 4.7,
    "from_deg": 129
   },
   {
    "hour": 13,
    "kn": 7.2,
    "from_deg": 175
   },
   {
    "hour": 14,
    "kn": 6.6,
    "from_deg": 162
   },
   {
    "hour": 15,
    "kn": 4.9,
    "from_deg": 88
   },
   {
    "hour": 16,
    "kn": 4.9,
    "from_deg": 64
   },
   {
    "hour": 17,
    "kn": 4.7,
    "from_deg": 99
   }
  ]
 },
 "window": null,
 "window_reason": "none_good",
 "preference": "mid",
 "thunder": {
  "known": true,
  "slots": [
   {
    "slot": "AM",
    "start_hour": 6,
    "end_hour": 12,
    "text": "Fair (Day)",
    "thundery": false
   },
   {
    "slot": "PM",
    "start_hour": 12,
    "end_hour": 18,
    "text": "Fair (Day)",
    "thundery": false
   }
  ],
  "overlaps_window": false
 },
 "next_2_hours": null,
 "model_vs_measured": {
  "model_kn": 2.7,
  "measured_kn": 4.0,
  "gap_kn": 1.3,
  "differs": false
 },
 "provisional_choices": {
  "window_hours": 2.0,
  "step_hours": 0.5,
  "first_hour": 9,
  "last_hour": 17,
  "last_start_hour": 15.0,
  "model_measured_gap_kn": 3.0,
  "preference_by_level": {
   "advanced": "high",
   "intermediate": "mid",
   "default": "low"
  },
  "thunder_overlap": "any overlap with a morning or afternoon NEA says is thundery"
 }
};
export const LIVE = {
 "available": true,
 "generated_at": "2026-12-08T17:28:10.067435+08:00",
 "source": {
  "name": "MET Norway",
  "credit": "Weather data from MET Norway",
  "model_updated_at": "2026-12-08T17:19:52+08:00",
  "fetched_at": "2026-12-08T17:28:09.239800+08:00"
 },
 "day": {
  "date": "2026-12-08",
  "start_hour": 9,
  "end_hour": 17,
  "first_hour": 17,
  "now_hour": 17.47,
  "hours": [
   {
    "hour": 9,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 10,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 11,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 12,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 13,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 14,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 15,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 16,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 17,
    "kn": 4.7,
    "from_deg": 32
   }
  ]
 },
 "window": null,
 "window_reason": "none_left",
 "preference": "low",
 "thunder": {
  "known": true,
  "slots": [
   {
    "slot": "PM",
    "start_hour": 12,
    "end_hour": 18,
    "text": "Thundery Showers",
    "thundery": true
   }
  ],
  "overlaps_window": false
 },
 "next_2_hours": {
  "area": "Pasir Ris",
  "area_km": 1.8,
  "text": "Cloudy",
  "thundery": false,
  "valid_from": "2026-12-08T17:00:00+08:00",
  "valid_to": "2026-12-08T19:00:00+08:00",
  "valid_text": "5.00 pm to 7.00 pm",
  "updated_at": "2026-12-08T17:21:46+08:00"
 },
 "model_vs_measured": null,
 "provisional_choices": {
  "window_hours": 2.0,
  "step_hours": 0.5,
  "first_hour": 9,
  "last_hour": 17,
  "last_start_hour": 15.0,
  "model_measured_gap_kn": 3.0,
  "preference_by_level": {
   "advanced": "high",
   "intermediate": "mid",
   "default": "low"
  },
  "thunder_overlap": "any overlap with a morning or afternoon NEA says is thundery"
 }
};

// Made by the backend's own code: after 7pm with the model not even asked, and a morning when the model is down.
export const EVENING = {
 "available": true,
 "generated_at": "2026-12-08T19:10:00+08:00",
 "now_hour": 19.17,
 "source": {
  "name": "MET Norway",
  "credit": "Weather data from MET Norway",
  "model_updated_at": null,
  "fetched_at": null
 },
 "day": {
  "date": "2026-12-08",
  "start_hour": 9,
  "end_hour": 17,
  "first_hour": null,
  "now_hour": 19.17,
  "hours": [
   {
    "hour": 9,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 10,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 11,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 12,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 13,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 14,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 15,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 16,
    "kn": null,
    "from_deg": null
   },
   {
    "hour": 17,
    "kn": null,
    "from_deg": null
   }
  ]
 },
 "window": null,
 "window_reason": "none_left",
 "preference": "low",
 "thunder": {
  "known": true,
  "slots": [
   {
    "slot": "AM",
    "start_hour": 6,
    "end_hour": 12,
    "text": "Fair (Day)",
    "thundery": false
   },
   {
    "slot": "PM",
    "start_hour": 12,
    "end_hour": 18,
    "text": "Thundery Showers",
    "thundery": true
   }
  ],
  "overlaps_window": false
 },
 "next_2_hours": {
  "area": "Pasir Ris",
  "area_km": 1.8,
  "text": "Cloudy",
  "thundery": false,
  "valid_from": "2026-12-08T19:00:00+08:00",
  "valid_to": "2026-12-08T21:00:00+08:00",
  "valid_text": "4.30 pm to 6.30 pm",
  "updated_at": "2026-12-08T19:02:00+08:00"
 },
 "model_vs_measured": null,
 "provisional_choices": {
  "window_hours": 2.0,
  "step_hours": 0.5,
  "first_hour": 9,
  "last_hour": 17,
  "last_start_hour": 15.0,
  "model_measured_gap_kn": 3.0,
  "preference_by_level": {
   "advanced": "high",
   "intermediate": "mid",
   "default": "low"
  },
  "thunder_overlap": "any overlap with a morning or afternoon NEA says is thundery"
 }
};
export const MODEL_DOWN = {
 "available": true,
 "generated_at": "2026-12-08T09:10:00+08:00",
 "now_hour": 9.17,
 "source": {
  "name": "MET Norway",
  "credit": "Weather data from MET Norway",
  "model_updated_at": null,
  "fetched_at": null
 },
 "day": null,
 "window": null,
 "window_reason": "no_forecast",
 "preference": "low",
 "thunder": {
  "known": true,
  "slots": [
   {
    "slot": "AM",
    "start_hour": 6,
    "end_hour": 12,
    "text": "Fair (Day)",
    "thundery": false
   },
   {
    "slot": "PM",
    "start_hour": 12,
    "end_hour": 18,
    "text": "Thundery Showers",
    "thundery": true
   }
  ],
  "overlaps_window": false
 },
 "next_2_hours": {
  "area": "Pasir Ris",
  "area_km": 1.8,
  "text": "Cloudy",
  "thundery": false,
  "valid_from": "2026-12-08T09:00:00+08:00",
  "valid_to": "2026-12-08T11:00:00+08:00",
  "valid_text": "4.30 pm to 6.30 pm",
  "updated_at": "2026-12-08T09:02:00+08:00"
 },
 "model_vs_measured": null,
 "provisional_choices": {
  "window_hours": 2.0,
  "step_hours": 0.5,
  "first_hour": 9,
  "last_hour": 17,
  "last_start_hour": 15.0,
  "model_measured_gap_kn": 3.0,
  "preference_by_level": {
   "advanced": "high",
   "intermediate": "mid",
   "default": "low"
  },
  "thunder_overlap": "any overlap with a morning or afternoon NEA says is thundery"
 }
};
