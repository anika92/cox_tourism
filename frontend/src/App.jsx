import React, { useState, useEffect } from "react";
import axios from "axios";
import CoxBotWidget from "./components/CoxBotWidget";

const API_BASE = "http://127.0.0.1:8000/api/v1";

// ============ CATEGORY CONFIGURATION ============
const CATEGORIES = [
  { name: "Hotel", icon: "🏨", color: "from-blue-600 to-blue-400" },
  { name: "Food", icon: "🍜", color: "from-amber-600 to-amber-400" },
  { name: "Location", icon: "🏖️", color: "from-cyan-600 to-cyan-400" },
  { name: "Activity", icon: "🎢", color: "from-purple-600 to-purple-400" },
];

const compressImage = (file) => {
  return new Promise((resolve) => {
    if (!file || !file.type || !file.type.startsWith("image/")) {
      return resolve(file);
    }
    const reader = new FileReader();
    reader.readAsDataURL(file);
    reader.onload = (event) => {
      const img = new Image();
      img.src = event.target.result;
      img.onload = () => {
        const canvas = document.createElement("canvas");
        const MAX_WIDTH = 800;
        let width = img.width;
        let height = img.height;
        if (width > MAX_WIDTH) {
          height = Math.round((height * MAX_WIDTH) / width);
          width = MAX_WIDTH;
        }
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, width, height);
        canvas.toBlob((blob) => resolve(blob || file), "image/jpeg", 0.8);
      };
      img.onerror = () => resolve(file);
    };
    reader.onerror = () => resolve(file);
  });
};

export default function App() {
  // ============ STATE DECLARATIONS ============
  const [activeTab, setActiveTab] = useState("search");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [textQuery, setTextQuery] = useState("");
  const [selectedImage, setSelectedImage] = useState(null);
  const [imagePreview, setImagePreview] = useState(null);
  const [radiusKm, setRadiusKm] = useState(5.0);
  const [aiQuestion, setAiQuestion] = useState("");
  const [aiAnswer, setAiAnswer] = useState("");
  const [weather, setWeather] = useState(null);
  const [imageAnalysis, setImageAnalysis] = useState(null);
  const [searchHistory, setSearchHistory] = useState([]);
  const [favorites, setFavorites] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState(null);

  const isFavorite = (spotId) => favorites.some(fav => fav.id === spotId);

  // ============ HELPER FUNCTIONS - DEFINE BEFORE EFFECTS ============
  const addToHistory = (query) => {
    if (!query || query.trim() === "") return;
    const updated = [
      query,
      ...searchHistory.filter((h) => h !== query),
    ].slice(0, 10);
    setSearchHistory(updated);
  };

  const getCategoryBadgeClass = (category) => {
    const categoryConfig = CATEGORIES.find(
      (c) => c.name.toLowerCase() === category?.toLowerCase()
    );
    if (categoryConfig) {
      return `bg-gradient-to-r ${categoryConfig.color} text-white`;
    }
    return "bg-slate-600 text-slate-200";
  };

  const toggleFavorite = (spot) => {
    if (isFavorite(spot.id)) {
      setFavorites(favorites.filter((fav) => fav.id !== spot.id));
    } else {
      setFavorites([...favorites, spot]);
    }
  };

  const handleVoiceSearch = () => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Browser does not support voice search. Try Chrome or Edge.");
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.start();
    recognition.onresult = (event) => {
      const transcript = Array.from(event.results)
        .map((result) => result[0].transcript)
        .join("");
      setTextQuery(transcript);
    };
    recognition.onerror = () => setError("Voice recognition failed");
  };

  // Group results by category
  const groupedResults = results.reduce((acc, spot) => {
    const category = spot.category || "Other";
    if (!acc[category]) {
      acc[category] = [];
    }
    acc[category].push(spot);
    return acc;
  }, {});

  // ============ EFFECTS ============
  useEffect(() => {
    const savedFavs = localStorage.getItem("coxbazar_favorites");
    const savedHistory = localStorage.getItem("coxbazar_history");
    if (savedFavs) setFavorites(JSON.parse(savedFavs));
    if (savedHistory) setSearchHistory(JSON.parse(savedHistory));

    fetchAllSpots();
    fetch(
      "https://api.open-meteo.com/v1/forecast?latitude=21.4272&longitude=91.9702&current_weather=true"
    )
      .then((res) => res.json())
      .then((data) => setWeather(data.current_weather))
      .catch(() => {});
  }, []);

  useEffect(() => {
    localStorage.setItem("coxbazar_favorites", JSON.stringify(favorites));
  }, [favorites]);

  useEffect(() => {
    localStorage.setItem("coxbazar_history", JSON.stringify(searchHistory));
  }, [searchHistory]);

  // ============ ASYNC FUNCTIONS ============
  const fetchAllSpots = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await axios.get(`${API_BASE}/spots`);
      setResults(res.data);
      setSelectedCategory(null);
    } catch (err) {
      setError("Backend connection failed.");
    } finally {
      setLoading(false);
    }
  };

  const fetchSpotsByCategory = async (category) => {
    setLoading(true);
    setError(null);
    setSelectedCategory(category);
    try {
      const res = await axios.get(`${API_BASE}/spots/by-category`, {
        params: { category },
      });
      setResults(res.data || []);
    } catch (err) {
      // Fallback: filter local results by category
      const filtered = results.filter(
        (spot) => spot.category?.toLowerCase() === category.toLowerCase()
      );
      setResults(filtered.length > 0 ? filtered : []);
      if (filtered.length === 0) {
        setError(`No spots found in ${category} category.`);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleTabChange = (newTab) => {
    setActiveTab(newTab);
    setError(null);
    setSelectedImage(null);
    setImagePreview(null);
    setImageAnalysis(null);
  };

  const handleTextSearch = async (e) => {
    e?.preventDefault();
    if (!textQuery.trim()) return fetchAllSpots();

    setLoading(true);
    setError(null);

    try {
      // Use simple filter search
      const res = await axios.get(`${API_BASE}/filter-search`, {
        params: { q: textQuery },
      });

      const data = res.data;
      setResults(data.matched_spots || []);
      setAiAnswer(""); // Clear AI answer for search tab

      addToHistory(textQuery);
    } catch (err) {
      console.error("Search error:", err);
      setError(err.response?.data?.detail || "Search failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const handleImageFileChange = (e) => {
    const file = e.target.files[0];
    if (file) {
      setSelectedImage(file);
      setImagePreview(URL.createObjectURL(file));
      setImageAnalysis(null);
    }
  };

  const handleImageSearch = async (e) => {
    e?.preventDefault();
    if (!selectedImage) {
      setError("Please select an image first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const compressedFile = await compressImage(selectedImage);
      const formData = new FormData();
      formData.append("file", compressedFile, selectedImage.name || "uploaded.jpg");
      const userQuestion = textQuery.trim() || "";

      const res = await axios.post(
        `${API_BASE}/search/image/smart`,
        formData,
        { params: { question: userQuestion, limit: 5 } }
      );

      setImageAnalysis(res.data);
      addToHistory(`📸 Image: ${res.data.detected_category}`);
    } catch (err) {
      setError(err.response?.data?.detail || "Image analysis failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleNearbySearch = (customRadius) => {
    const targetRadius = customRadius || radiusKm;
    setLoading(true);
    setError(null);
    setResults([]);

    const executeNearbyQuery = async (lat, lon) => {
      try {
        const res = await axios.get(`${API_BASE}/spots/nearby`, {
          params: { lat, lon, radius_km: targetRadius },
        });
        setResults(res.data);
      } catch (err) {
        setError("Failed to fetch nearby tourist spots.");
      } finally {
        setLoading(false);
      }
    };

    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => executeNearbyQuery(pos.coords.latitude, pos.coords.longitude),
        () => {
          console.warn("Location access denied. Using Cox's Bazar center.");
          executeNearbyQuery(21.4272, 91.9702);
        }
      );
    } else {
      executeNearbyQuery(21.4272, 91.9702);
    }
  };

  const handleAskAI = async (e) => {
    e.preventDefault();
    if (!aiQuestion.trim()) return;
    setLoading(true);
    setError(null);
    setAiAnswer("");
    try {
      const res = await axios.get(`${API_BASE}/ask-ai`, {
        params: { question: aiQuestion, lang: "auto" },
      });

      // ✅ Safely extract the string from the nested response object
      const aiData = res.data.ai_answer;
      let answerText = "No response.";

      if (typeof aiData === "string") {
        answerText = aiData;
      } else if (aiData && typeof aiData === "object") {
        answerText = aiData.response || aiData.message || JSON.stringify(aiData);
      } else if (typeof res.data.response === "string") {
        answerText = res.data.response;
      }

      setAiAnswer(answerText);
      addToHistory(`🤖 ${aiQuestion}`);
    } catch (err) {
      console.error("Ask AI error:", err);
      setError("AI unavailable.");
    } finally {
      setLoading(false);
    }
  };
  // ============ RENDER ============
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950">
      <header className="sticky top-0 z-50 bg-slate-950/90 backdrop-blur border-b border-slate-800">
        <div className="max-w-6xl mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="text-3xl">🤖</span>
            <div>
              <h1 className="text-xl font-bold text-slate-100">CoxBot</h1>
              <p className="text-xs text-slate-400">Cox's Bazar Travel AI</p>
            </div>
          </div>
          {weather && (
            <div className="text-sm text-slate-300">
              🌡️ {weather.temperature}°C | Wind: {weather.windspeed} km/h
            </div>
          )}
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-6">
        {/* TAB NAVIGATION */}
        <div className="flex gap-2 mb-8 overflow-x-auto pb-2">
          {[
            { id: "search", label: "🔍 Search" },
            { id: "category", label: "📂 Browse" },
            { id: "image", label: "📸 Image" },
            { id: "nearby", label: "📍 Nearby" },
            { id: "ai", label: "🤖 Ask AI" },
            { id: "favorites", label: "❤️ Favorites" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => handleTabChange(tab.id)}
              className={`px-4 py-2 rounded-lg font-semibold whitespace-nowrap transition ${
                activeTab === tab.id
                  ? "bg-cyan-500 text-slate-950 shadow-lg shadow-cyan-500/50"
                  : "bg-slate-800 text-slate-300 hover:bg-slate-700"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* TAB 1: TEXT SEARCH */}
        {activeTab === "search" && (
          <div className="max-w-2xl mx-auto mb-10">
            <form onSubmit={handleTextSearch} className="mb-6">
              <div className="relative flex items-center gap-2">
                <input
                  type="text"
                  placeholder="Search hotels, food, activities, locations..."
                  value={textQuery}
                  onChange={(e) => setTextQuery(e.target.value)}
                  className="flex-1 py-4 pl-5 pr-16 bg-slate-900 border border-slate-800 rounded-2xl text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500 shadow-xl"
                />
                <button
                  type="submit"
                  disabled={loading}
                  className="px-5 py-2.5 bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold rounded-xl transition shadow-lg shadow-cyan-500/20 disabled:opacity-50"
                >
                  Search
                </button>
                <button
                  type="button"
                  onClick={handleVoiceSearch}
                  className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl transition"
                  title="Voice Search"
                >
                  🎤
                </button>
              </div>
            </form>

            {searchHistory.length > 0 && (
              <div className="mb-6">
                <p className="text-xs text-slate-400 mb-2">Recent Searches:</p>
                <div className="flex flex-wrap gap-2">
                  {searchHistory.map((query, idx) => (
                    <button
                      key={idx}
                      onClick={() => {
                        setTextQuery(query);
                        handleTextSearch({ preventDefault: () => {} });
                      }}
                      className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs rounded-lg transition"
                    >
                      {query}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: BROWSE BY CATEGORY */}
        {activeTab === "category" && (
          <div className="mb-10">
            <h2 className="text-2xl font-bold mb-6 text-slate-100">
              Browse by Category
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
              {CATEGORIES.map((cat) => (
                <button
                  key={cat.name}
                  onClick={() => fetchSpotsByCategory(cat.name)}
                  className={`p-4 rounded-xl font-bold text-white transition transform hover:scale-105 ${
                    selectedCategory === cat.name
                      ? `bg-gradient-to-r ${cat.color} shadow-lg`
                      : `bg-gradient-to-r ${cat.color} opacity-60 hover:opacity-100`
                  }`}
                >
                  <div className="text-3xl mb-2">{cat.icon}</div>
                  <div className="text-sm">{cat.name}</div>
                </button>
              ))}
              <button
                onClick={fetchAllSpots}
                className="p-4 rounded-xl font-bold bg-gradient-to-r from-gray-600 to-gray-400 text-white transition transform hover:scale-105"
              >
                <div className="text-3xl mb-2">📋</div>
                <div className="text-sm">All Spots</div>
              </button>
            </div>
          </div>
        )}

        {/* TAB 3: IMAGE SEARCH */}
        {activeTab === "image" && (
          <div className="max-w-2xl mx-auto mb-10">
            <form onSubmit={handleImageSearch} className="mb-6">
              <div className="mb-4">
                <input
                  type="file"
                  onChange={handleImageFileChange}
                  accept="image/*"
                  className="block w-full text-slate-300 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:bg-cyan-500 file:text-slate-950 file:font-bold file:cursor-pointer"
                />
              </div>

              {imagePreview && (
                <div className="mb-4">
                  <img
                    src={imagePreview}
                    alt="Preview"
                    className="max-w-full h-64 rounded-lg object-cover"
                  />
                </div>
              )}

              <input
                type="text"
                placeholder="Ask a question about the image (optional)..."
                value={textQuery}
                onChange={(e) => setTextQuery(e.target.value)}
                className="w-full py-3 px-4 bg-slate-900 border border-slate-800 rounded-xl text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500 mb-4"
              />

              <button
                type="submit"
                disabled={loading || !selectedImage}
                className="w-full py-3 bg-cyan-500 hover:bg-cyan-400 disabled:bg-slate-600 text-slate-950 font-bold rounded-xl transition shadow-lg shadow-cyan-500/20"
              >
                Analyze Image
              </button>
            </form>

            {imageAnalysis && (
              <div className="bg-slate-900/90 rounded-2xl border border-cyan-500/30 p-6 mb-8">
                <h3 className="text-cyan-400 font-bold mb-2">📸 AI Analysis</h3>
                <p className="text-slate-200 text-sm mb-4">
                  {imageAnalysis.ai_description}
                </p>
                <div className="flex flex-wrap gap-2">
                  {imageAnalysis.identified_items?.map((item, idx) => (
                    <span
                      key={idx}
                      className="px-2 py-1 bg-amber-500/20 text-amber-300 text-xs rounded"
                    >
                      {item}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 4: NEARBY */}
        {activeTab === "nearby" && (
          <div className="max-w-2xl mx-auto mb-10">
            <h2 className="text-2xl font-bold mb-4">🗺️ Nearby Spots</h2>
            <div className="space-y-4 mb-6">
              <p className="text-slate-400 text-sm">Search radius:</p>
              <div className="flex gap-2">
                {[1, 2, 5, 10, 20].map((r) => (
                  <button
                    key={r}
                    onClick={() => setRadiusKm(r)}
                    className={`px-4 py-2 rounded-lg text-sm font-bold transition ${
                      radiusKm === r
                        ? "bg-cyan-500 text-slate-950"
                        : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                    }`}
                  >
                    {r} km
                  </button>
                ))}
              </div>
              <button
                onClick={() => handleNearbySearch(radiusKm)}
                className="w-full py-3 bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold rounded-xl transition shadow-lg shadow-cyan-500/20"
              >
                Re-scan GPS Location
              </button>
            </div>
          </div>
        )}

        {/* TAB 5: ASK AI */}
        {activeTab === "ai" && (
          <div className="max-w-2xl mx-auto mb-10">
            <form onSubmit={handleAskAI} className="mb-6">
              <div className="relative flex items-center">
                <input
                  type="text"
                  placeholder="Ask anything (e.g. 'What are top 3 seafood spots?')..."
                  value={aiQuestion}
                  onChange={(e) => setAiQuestion(e.target.value)}
                  className="w-full py-4 pl-5 pr-32 bg-slate-900 border border-slate-800 rounded-2xl text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500 shadow-xl"
                />
                <button
                  type="submit"
                  disabled={loading}
                  className="absolute right-2.5 px-5 py-2.5 bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold rounded-xl transition shadow-lg shadow-cyan-500/20 disabled:opacity-50"
                >
                  Ask AI
                </button>
              </div>
            </form>

            {aiAnswer && (
              <div className="p-6 bg-slate-900/90 rounded-2xl border border-cyan-500/30 shadow-xl">
                <div className="flex items-center gap-2 mb-3 text-cyan-400 font-bold text-sm">
                  <span>🤖 AI Assistant Answer</span>
                </div>
                <p className="text-slate-200 text-sm leading-relaxed whitespace-pre-line">
                  {aiAnswer}
                </p>
              </div>
            )}
          </div>
        )}

        {/* TAB 6: FAVORITES */}
        {activeTab === "favorites" && (
          <div>
            <h2 className="text-2xl font-bold text-center mb-6">
              ❤️ Your Saved Spots ({favorites.length})
            </h2>
            {favorites.length === 0 ? (
              <div className="text-center py-12 text-slate-500">
                <p className="text-lg">No favorites yet</p>
                <p className="text-xs mt-2">
                  Click the heart icon on any spot to save it
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {favorites.map((spot, idx) => (
                  <SpotCard
                    key={spot.id || idx}
                    spot={spot}
                    isFavorite={true}
                    onToggleFavorite={() => toggleFavorite(spot)}
                    getCategoryBadgeClass={getCategoryBadgeClass}
                  />
                ))}
              </div>
            )}
          </div>
        )}

        {/* ERROR */}
        {error && (
          <div className="max-w-md mx-auto mb-6 p-4 bg-rose-500/10 border border-rose-500/30 rounded-xl text-rose-400 text-sm text-center">
            ⚠️ {error}
          </div>
        )}

        {/* LOADING */}
        {loading && (
          <div className="text-center py-12">
            <div className="inline-block w-8 h-8 border-4 border-cyan-500/20 border-t-cyan-500 rounded-full animate-spin mb-3"></div>
            <p className="text-xs text-slate-400">
              Processing request & searching database...
            </p>
          </div>
        )}

        {/* RESULTS GROUPED BY CATEGORY */}
        {!loading &&
          !error &&
          (activeTab === "search" ||
            activeTab === "category" ||
            activeTab === "nearby") &&
          results.length > 0 && (
            <div>
              <div className="flex justify-between items-center mb-6">
                <h3 className="text-lg font-bold text-slate-200">
                  {results.length} Recommendations Found
                </h3>
                <button
                  onClick={fetchAllSpots}
                  className="text-xs text-cyan-400 hover:underline"
                >
                  Reset All Spots
                </button>
              </div>

              {Object.entries(groupedResults).map(([category, spots]) => (
                <div key={category} className="mb-10">
                  <div className="flex items-center gap-3 mb-4">
                    <span className="text-2xl">
                      {CATEGORIES.find(
                        (c) => c.name.toLowerCase() === category.toLowerCase()
                      )?.icon || "📍"}
                    </span>
                    <h3 className="text-xl font-bold text-slate-100">
                      {category}
                    </h3>
                    <span className="text-xs bg-slate-800 text-slate-400 px-3 py-1 rounded-full">
                      {spots.length} spots
                    </span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                    {spots.map((spot, idx) => (
                      <SpotCard
                        key={spot.id || idx}
                        spot={spot}
                        isFavorite={isFavorite(spot.id)}
                        onToggleFavorite={() => toggleFavorite(spot)}
                        getCategoryBadgeClass={getCategoryBadgeClass}
                        showDistance={activeTab === "nearby"}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

        {/* EMPTY STATE */}
        {!loading &&
          !error &&
          (activeTab === "search" ||
            activeTab === "category" ||
            activeTab === "nearby") &&
          results.length === 0 && (
            <div className="text-center py-16 text-slate-500 bg-slate-900/50 rounded-2xl border border-slate-800">
              <p className="text-lg">No matching tourist spots found.</p>
              <p className="text-xs mt-1">Try another search term or category.</p>
            </div>
          )}
      </main>

      <CoxBotWidget />
    </div>
  );
}

// ============ SPOT CARD COMPONENT ============
function SpotCard({
  spot,
  isFavorite,
  onToggleFavorite,
  getCategoryBadgeClass,
  showDistance = false,
}) {
  return (
    <div className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-2xl overflow-hidden shadow-xl transition hover:-translate-y-1 flex flex-col">
      {/* IMAGE SECTION */}
      <div className="relative h-48 bg-slate-950 overflow-hidden">
        {spot.image_url && (
          <img
            src={spot.image_url}
            alt={spot.title}
            className="w-full h-full object-cover hover:scale-110 transition duration-300"
            onError={(e) => {
              e.target.style.display = "none";
            }}
          />
        )}
        <span
          className={`absolute top-3 left-3 text-xs font-extrabold px-3 py-1 rounded-full shadow-md ${getCategoryBadgeClass(
            spot.category
          )}`}
        >
          {spot.category}
        </span>

        {showDistance && spot.distance !== undefined && (
          <span className="absolute bottom-3 right-3 text-xs font-bold px-2.5 py-1 rounded-md bg-slate-950/80 text-cyan-400 backdrop-blur border border-cyan-500/30">
            📏 {Number(spot.distance).toFixed(2)} km away
          </span>
        )}

        <button
          onClick={onToggleFavorite}
          className="absolute top-3 right-3 w-8 h-8 bg-slate-950/80 hover:bg-slate-900 rounded-full flex items-center justify-center text-sm transition"
        >
          {isFavorite ? "❤️" : "🤍"}
        </button>
      </div>

      {/* CONTENT SECTION */}
      <div className="p-5 flex-1 flex flex-col justify-between">
        <div>
          <h4 className="font-bold text-base text-slate-100 mb-1">
            {spot.title}
          </h4>
          <p className="text-xs text-slate-400 mb-3 flex items-center gap-1">
            📍 {spot.location_name || "Cox's Bazar, Bangladesh"}
          </p>
          <p className="text-xs text-slate-300 line-clamp-3 leading-relaxed mb-4">
            {spot.description}
          </p>
        </div>

        {spot.must_try?.length > 0 && (
          <div className="mb-3">
            <p className="text-xs font-semibold text-slate-400 mb-1">Must Try:</p>
            <div className="flex flex-wrap gap-1">
              {spot.must_try.slice(0, 3).map((item, i) => (
                <span
                  key={i}
                  className="text-xs bg-amber-500/20 text-amber-300 px-2 py-0.5 rounded"
                >
                  {item}
                </span>
              ))}
            </div>
          </div>
        )}

        <div className="pt-3 border-t border-slate-800/80 flex justify-between items-center text-xs text-slate-400 mb-3">
          <span>💰 {spot.price_range || (spot.details_json?.price_range) || "N/A"}</span>
          <span>⭐ {spot.rating || (spot.details_json?.rating) || "4.8"}</span>
        </div>

        {spot.google_maps_url && (
          <a
            href={spot.google_maps_url}
            target="_blank"
            rel="noopener noreferrer"
            className="block text-center bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-400 py-2 rounded-lg text-xs font-bold transition"
          >
            🗺️ Get Directions
          </a>
        )}
      </div>
    </div>
  );
}