const React = window.React;
const { useState, useEffect } = React;
const { 
    BarChart, 
    Bar, 
    LineChart, 
    Line, 
    XAxis, 
    YAxis, 
    CartesianGrid, 
    Tooltip, 
    Legend, 
    ResponsiveContainer,
    PieChart,
    Pie,
    Cell
} = Recharts;

// Daily Flood Forecast Component
const DailyFloodForecast = () => (
    <div className="mb-6 rounded-lg border border-amber-300 bg-amber-50 p-4 text-amber-900" role="note">
        <h2 className="font-semibold">Flood forecasting is not configured</h2>
        <p>This app does not calculate verified flood forecasts. Follow current PAGASA and local-government advisories; do not use this dashboard alone to make safety or evacuation decisions.</p>
    </div>
);
const FirePieChart = ({ data, colors }) => {
    // Make sure we have valid data by filtering out any entries with missing or zero values
    const validData = data.filter(item => 
        item && 
        typeof item.totalIncidents === 'number' && 
        item.totalIncidents > 0 &&
        item.area
    );
    
    // Only include top 10 areas for better visualization
    const top10Data = validData.slice(0, 8);
    
    // Additional check for empty array after filtering
    if (!top10Data || top10Data.length === 0) {
        return (
            <div className="text-center p-4 flex items-center justify-center h-full">
                <div className="bg-gray-100 rounded-lg p-6 shadow-inner">
                    <svg className="w-12 h-12 text-gray-400 mx-auto mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"></path>
                    </svg>
                    <p className="text-gray-600">No fire incident data available</p>
                </div>
            </div>
        );
    }
    
    return (
        <ResponsiveContainer width="100%" height="100%">
            <PieChart>
                <Pie
                    data={top10Data}
                    cx="50%"
                    cy="50%"
                    labelLine={{
                        length: 0,        // First segment length (from outer edge of pie)
                        length2: 0,       // Second segment length (horizontal part)
                        strokeWidth: 2     // Line thickness
                    }}
                    outerRadius={120}
                    fill="#8884d8"
                    dataKey="totalIncidents"
                    nameKey="area"
                    label={({ name, percent }) => `${name} (${(percent * 100).toFixed(0)}%)`}
                >
                    {top10Data.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={colors[index % colors.length]} />
                    ))}
                </Pie>
                <Tooltip formatter={(value) => [`${value} incidents`, 'Total']} />
            </PieChart>
        </ResponsiveContainer>
    );
};  

// Main Emergency Dashboard Component
const EmergencyDashboard = () => {
    const [activeTab, setActiveTab] = useState('flooding');
    const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
    const [years, setYears] = useState([new Date().getFullYear()]);
    const [fireData, setFireData] = useState({});
    const [typhoonData, setTyphoonData] = useState({});
    const [fireProneAreas, setFireProneAreas] = useState([]);
    const [isLoading, setIsLoading] = useState(true);
    const [weatherForecast, setWeatherForecast] = useState(null);
    const [forecastError, setForecastError] = useState(false);  
    
    // Colors for charts
    const COLORS = ['#801100', '#D73502', '#FC6400', '#FF7500', '#FAC000'];
    
    useEffect(() => {
        const fetchData = async () => {
            setIsLoading(true);
            
            try {
                // Fetch fire data
                const fireResponse = await fetch('/api/fire_data');
                const fireResult = await fireResponse.json();
                
                console.log("Fire data from API:", fireResult);
                
                if (fireResult.years && fireResult.years.length > 0) {
                    setYears(fireResult.years);
                    // Set selected year to the most recent year by default
                    setSelectedYear(Math.max(...fireResult.years));
                }
                
                if (fireResult.fire_data) {
                    setFireData(fireResult.fire_data);
                }
                
                if (fireResult.fire_prone_areas && fireResult.fire_prone_areas.length > 0) {
                    console.log("Fire prone areas data received:", fireResult.fire_prone_areas);
                    
                    // Ensure all entries have the required properties
                    const processedAreas = fireResult.fire_prone_areas
                        .filter(area => area) // Filter out null/undefined entries
                        .map(area => ({
                            ...area,
                            totalIncidents: parseInt(area.totalIncidents) || 0,
                            avgScore: parseFloat(area.avgScore) || 0,
                            area: area.area || 'Unknown Area'
                        }))
                        .filter(area => area.totalIncidents > 0) // Only include areas with incidents
                        .sort((a, b) => b.avgScore - a.avgScore); // Sort by risk score (highest first)
                    
                    console.log("Processed fire prone areas:", processedAreas);
                    
                    if (processedAreas.length > 0) {
                        setFireProneAreas(processedAreas);
                    } else {
                        setFireProneAreas([]);
                    }
                } else {
                    setFireProneAreas([]);
                }
                
                // Fetch typhoon data
                const typhoonResponse = await fetch('/api/typhoon_data');
                const typhoonResult = await typhoonResponse.json();
                
                if (typhoonResult.typhoon_data) {
                    setTyphoonData(typhoonResult.typhoon_data);
                }
                
                setIsLoading(false);
            } catch (error) {
                console.error('Error fetching data:', error);
                setFireProneAreas([]);
                setIsLoading(false);
            }
        };
        fetchData();
    }, []);
    
    // Get the current data based on selected year
    const currentFireData = fireData[selectedYear] || [];
    const currentTyphoonData = typhoonData[selectedYear] || [];
    
    const getCurrentTyphoonData = () => {
        const currentDate = new Date();
        const currentMonth = currentDate.getMonth();
        const monthNames = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
        const currentMonthName = monthNames[currentMonth];
        
        const currentYearData = typhoonData[new Date().getFullYear()] || [];
        const currentMonthData = Array.isArray(currentYearData) ? 
            currentYearData.find(item => item.month === currentMonthName) : null;
        
        return currentMonthData || { 
            month: currentMonthName,
            cyclone_frequency: 0,
            typhoon_name: 'Check official advisories',
            wind_speed_kph: null,
            rainfall_mm: null
        };
    };
    
    const currentTyphoonInfo = getCurrentTyphoonData();
    
    // Handle tab switching
    const handleTabChange = (tab) => {
        setActiveTab(tab);
    };
    
    // Set up event listeners for tabs and year selector
    useEffect(() => {
        // Find all tab buttons
        const tabButtons = document.querySelectorAll('.tab-button');
        
        // Clean up any existing event listeners
        tabButtons.forEach(button => {
            const newButton = button.cloneNode(true);
            button.parentNode.replaceChild(newButton, button);
        });
        
        // Add click handlers to sync React state with button clicks
        document.querySelectorAll('.tab-button').forEach(button => {
            button.addEventListener('click', function() {
                const tab = this.getAttribute('data-tab');
                setActiveTab(tab);
                
                // Update active class on buttons
                document.querySelectorAll('.tab-button').forEach(btn => 
                    btn.classList.remove('active')
                );
                this.classList.add('active');
            });
        });
    
        const yearSelector = document.getElementById('year-selector');
        if (yearSelector) {
            // Set initial value
            yearSelector.value = selectedYear.toString();
            
            // Clean up existing event listener
            const newSelector = yearSelector.cloneNode(true);
            yearSelector.parentNode.replaceChild(newSelector, yearSelector);
            
            // Add event listener for changes
            document.getElementById('year-selector').addEventListener('change', function() {
                setSelectedYear(parseInt(this.value));
            });
        }
    }, [selectedYear]);
    
    // Effect for weather API
    useEffect(() => {
        // Only fetch weather data when the typhoon tab is active
        if (activeTab === 'typhoon') {
            const fetchWeatherData = async () => {
                try {
                    const response = await fetch('/api/weather');
                    
                    if (!response.ok) {
                        throw new Error('Weather API response was not ok');
                    }
                    
                    const data = await response.json();
                    
                    // Update DOM elements
                    const tempElement = document.getElementById('temperature');
                    const conditionElement = document.getElementById('condition');
                    const humidityElement = document.getElementById('humidity');
                    const lastUpdatedElement = document.getElementById('last-updated');
                    const weatherIconElement = document.getElementById('weather-icon');
                    
                    if (tempElement) tempElement.innerText = `${data.current.temp_c}°C`;
                    if (conditionElement) conditionElement.innerText = data.current.condition.text;
                    if (humidityElement) humidityElement.innerText = `${data.current.humidity}%`;
                    if (lastUpdatedElement) lastUpdatedElement.innerText = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
                    if (weatherIconElement) weatherIconElement.src = `https:${data.current.condition.icon}`;
                    
                    const windKph = Number(data.current.wind_kph || 0);
                    const currentRainfall = Number(data.current.precip_mm || 0);
                    const forecastDays = data.forecast && data.forecast.forecastday || [];
                    const forecastRainfall = forecastDays.length
                        ? Number(forecastDays[0].day.totalprecip_mm || 0)
                        : 0;
                    const displayRainfall = Math.max(currentRainfall, forecastRainfall);
                    const providerAlerts = data.alerts && Array.isArray(data.alerts.alert)
                        ? data.alerts.alert
                        : [];
                    const statusMessage = providerAlerts.length
                        ? 'Weather provider alert reported; verify with official advisories'
                        : 'Check official PAGASA and local advisories';

                    window.currentTyphoonInfo = {
                        month: new Date().toLocaleString('en-US', { month: 'long' }),
                        typhoon_name: statusMessage,
                        rainfall_mm: displayRainfall,
                        wind_speed_kph: windKph,
                        cyclone_frequency: 0
                    };

                    document.querySelectorAll('.typhoon-name').forEach(element => {
                        element.innerText = statusMessage;
                    });
                    document.querySelectorAll('.wind-speed-value').forEach(element => {
                        element.innerText = `${windKph} kph`;
                    });
                    document.querySelectorAll('.rainfall-value').forEach(element => {
                        element.innerText = `${displayRainfall} mm`;
                    });
                    document.querySelectorAll('.signal-level-value').forEach(element => {
                        element.innerText = 'Not provided; check official advisories';
                    });
                } catch (error) {
                    console.error('Error fetching Weather API data:', error);
                    setForecastError(true);
                    
                    // Update with error messages
                    const tempElement = document.getElementById('temperature');
                    const conditionElement = document.getElementById('condition');
                    const humidityElement = document.getElementById('humidity');
                    
                    if (tempElement) tempElement.innerText = 'Error';
                    if (conditionElement) conditionElement.innerText = 'Could not load weather data';
                    if (humidityElement) humidityElement.innerText = 'N/A';
                }
            };
            
            // Fetch weather data when tab is activated
            fetchWeatherData();
            
            // Set up an interval to refresh data every 30 minutes
            const intervalId = setInterval(fetchWeatherData, 30 * 60 * 1000);
            
            // Clean up the interval when the component unmounts or tab changes
            return () => clearInterval(intervalId);
        }
    }, [activeTab]);
    
    if (isLoading) {
        return (
            <div className="bg-white rounded-lg shadow-lg p-6">
                <div className="flex justify-center items-center h-64">
                    <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-blue-500"></div>
                    <p className="ml-4 text-lg">Loading emergency data...</p>
                </div>
            </div>
        );
    }
    
    return (
        <div className="bg-white rounded-lg shadow-lg p-6">
             <div className="mb-8">
               <h1 className="text-2xl font-bold text-gray-800 mb-2">Welcome to the Emegency Dashboard</h1>
               <p className="text-gray-600">Your central hub for updates. This dashboard provides critical data to support timely decision-making and coordinated emergency response efforts.</p>
             </div>
            
            {/* Tabs navigation */}
            <div className="flex flex-col md:flex-row md:justify-between md:items-center mb-6 border-b-2 border-blue-600 pb-2 space-y-4 md:space-y-0">
    <div className="flex flex-col md:flex-row gap-2 md:gap-4">
        <button
            onClick={() => handleTabChange('flooding')}
            data-tab="flooding"
            className={`tab-button px-4 py-2 font-medium text-sm rounded-t-lg flex items-center border-b-1 ${
                activeTab === 'flooding'
                    ? 'border-blue-400 text-blue-700 bg-blue-100'
                    : 'border-transparent text-gray-600 hover:text-gray-800 hover:bg-gray-100'
            }`}
        >
            <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M3 7c3-2 6 2 9 0s6-2 9 0" />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M3 12c3-2 6 2 9 0s6-2 9 0" />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M3 17c3-2 6 2 9 0s6-2 9 0" />
            </svg>
            Flooding
        </button>

        <button
            onClick={() => handleTabChange('fire')}
            data-tab="fire"
            className={`tab-button px-4 py-2 font-medium text-sm rounded-t-lg flex items-center border-b-1 ${
                activeTab === 'fire'
                    ? 'border-orange-400 text-orange-700 bg-orange-100'
                    : 'border-transparent text-gray-600 hover:text-gray-800 hover:bg-gray-100'
            }`}
        >
            <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M17.657 18.657A8 8 0 016.343 7.343S7 9 9 10c0-2 .5-5 2.986-7C14 5 16.09 5.777 17.656 7.343A7.975 7.975 0 0120 13a7.975 7.975 0 01-2.343 5.657z" />
            </svg>
            Fire
        </button>

        <button
            onClick={() => handleTabChange('typhoon')}
            data-tab="typhoon"
            className={`tab-button px-4 py-2 font-medium text-sm rounded-t-lg flex items-center border-b-1 ${
                activeTab === 'typhoon'
                    ? 'border-yellow-400 text-yellow-700 bg-yellow-100'
                    : 'border-transparent text-gray-600 hover:text-gray-800 hover:bg-gray-100'
            }`}
        >
            <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 10-9.78 2.096A4.001 4.001 0 003 15z" />
            </svg>
            Typhoon
        </button>
    </div>

    <div className="dashboard-actions flex flex-col md:flex-row items-start md:items-center gap-2 md:gap-2">
        <label htmlFor="year-selector" className="font-medium text-gray-700">Select Year:</label>
        <select 
            id="year-selector" 
            className="year-select border border-gray-300 rounded px-2 py-1"
            value={selectedYear}
            onChange={(e) => setSelectedYear(parseInt(e.target.value))}
        >
            {years.map(year => (
                <option key={year} value={year}>{year}</option>
            ))}
        </select>
    </div>
</div>


            {/* Flooding tab content with the DailyFloodForecast component */}
            {activeTab === 'flooding' && (
                <div>
                    {/* DailyFloodForecast component */}
                    <DailyFloodForecast />
                    
                    <div className="grid grid-cols-1 gap-6 mb-6">
                        {/* Flood Prone Areas List */}
                        <div className="bg-gray-50 p-6 rounded-lg shadow-lg">
                            <h2 className="text-xl font-semibold mb-4">Flood Risk Areas in Pasig</h2>
                            <div className="space-y-4 max-h-[600px] overflow-y-auto">
<p className="text-gray-700">Verified flood-zone data has not been configured for this deployment. Consult official local advisories.</p>
                            </div>
                        </div>
                    </div>
                </div>
            )}
            
            {/* Fire tab content */}
{activeTab === 'fire' && (
    <div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            {/* Fire Prone Areas Chart - FIXED version */}
            <div className="bg-gray-50 p-6 rounded-lg shadow-lg">
    <h2 className="text-xl font-semibold mb-4">Fire Prone Areas (Risk Assessment)</h2>
    <div className="h-96">
        {fireProneAreas && fireProneAreas.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
                <BarChart
                    data={fireProneAreas.filter(area => 
                        area && 
                        typeof area.avgScore === 'number' && 
                        typeof area.area === 'string' &&
                        area.totalIncidents > 0
                    ).slice(0, 10)} // Only show top 10 for better visualization
                    layout="vertical"
                    margin={{ top: 20, right: 10, left: 70, bottom: 10 }}
                >
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis 
                        type="number" 
                        domain={[0, 10]} 
                        tick={{ fontSize: 14 }} 
                    />
                    <YAxis 
                        dataKey="area" 
                        type="category" 
                        tick={{ fontSize: 14 }}
                        width={100}
                    />
                    <Tooltip 
                        formatter={(value) => [`${value.toFixed(1)}`, 'Risk Score']} 
                        contentStyle={{ fontSize: '14px' }} 
                    />
                    <Legend wrapperStyle={{ fontSize: '14px' }} />
                    <Bar dataKey="avgScore" name="Fire Risk Score" fill="#FF8042" barSize={20}>
                        {fireProneAreas.map((entry, index) => {
                            let barColor = "#FF8042"; // Default color
                            
                            // Color based on risk level if available
                            if (entry.riskLevel === 'high') {
                                barColor = "#ef4444"; // Red
                            } else if (entry.riskLevel === 'medium') {
                                barColor = "#f59e0b"; // Amber
                            } else if (entry.riskLevel === 'low') {
                                barColor = "#3b82f6"; // Blue
                            }
                            
                            return <Cell key={`cell-${index}`} fill={barColor} />;
                        })}
                    </Bar>
                </BarChart>
            </ResponsiveContainer>
        ) : (
            <div className="flex h-full items-center justify-center">
                <div className="bg-gray-100 rounded-lg p-6 shadow-inner">
                    <p className="text-gray-600">No risk assessment data available</p>
                </div>
            </div>
        )}
    </div>
</div>
            
            {/* Fire Incidents per Month Chart */}
            <div className="bg-white p-6 rounded-lg shadow-md">
                <h2 className="text-lg font-semibold mb-4">Fire Incidents per Month ({selectedYear})</h2>
                <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                            data={currentFireData}
                            margin={{ top: 10, right: 30, left: 20, bottom: 30 }}
                        >
                            <CartesianGrid strokeDasharray="3 3" />
                            <XAxis dataKey="month" />
                            <YAxis />
                            <Tooltip />
                            <Legend />
                            <Bar dataKey="incidents" name="Number of Incidents" fill="#FF8042" />
                        </BarChart>
                    </ResponsiveContainer>
                </div>
            </div>
        </div>
        
        {/* Fire Incidents by Area - Using the improved FirePieChart component */}
        <div className="bg-white p-6 rounded-lg shadow-md">
            <h2 className="text-xl font-bold mb-4">Fire Incidents by Area</h2>
            <div className="grid grid-cols-1 md:grid-cols-1 gap-8">
                <div className="h-96"> 
                    <FirePieChart data={fireProneAreas} colors={COLORS} />
                </div>
            </div>
        </div>
    </div>
)}
            
            {/* Typhoon tab content */}
            {activeTab === 'typhoon' && (
                <div>
                    <div className="bg-yellow-50 p-4 rounded-lg mb-6">
                        <h2 className="text-lg font-semibold mb-2">Current Weather Status</h2>
                        
                        {/* Integrated Weather & Typhoon Dashboard */}
                        <div className="bg-white rounded-lg shadow-md p-4">
                            <div className="flex flex-col md:flex-row gap-4">
                                {/* Current Weather Section */}
                                <div className="flex-1 bg-blue-50 p-4 rounded-lg border border-blue-100">
                                    <h3 className="text-lg font-medium mb-2 text-blue-700">Current Weather</h3>
                                    <div className="flex items-center mb-4">
                                    <img 
                                        id="weather-icon"
                                        src="https://cdn.weatherapi.com/weather/64x64/day/116.png" 
                                        alt="Weather condition" 
                                        className="w-16 h-16 mr-3"
                                    />
                                    <div>
                                        <p className="text-3xl font-bold text-blue-800" id="temperature">Loading...</p>
                                        <p className="text-blue-600" id="condition">Loading...</p>
                                    </div>
                                    </div>
                                    <div className="grid grid-cols-1 gap-2">
                                    <div className="bg-white p-3 rounded shadow border border-gray-200">
                                        <p className="text-gray-500 text-sm">Humidity</p>
                                        <p className="text-xl font-bold text-blue-600" id="humidity">Loading...</p>
                                    </div>
                                    <div className="bg-white p-3 rounded shadow border border-gray-200">
                                        <p className="text-gray-500 text-sm">Last Updated</p>
                                        <p className="text-lg font-bold text-blue-600" id="last-updated">
                                        {new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                                        </p>
                                    </div>
                                    </div>
                                </div>
                            
                                {/* Typhoon Information Section */}
                                <div className="flex-1 bg-yellow-50 p-4 rounded-lg border border-yellow-100">
                                    <h3 className="text-lg font-medium mb-2 text-yellow-700 typhoon-name">
                                    {currentTyphoonInfo.typhoon_name || 'Check official advisories'}
                                    </h3>
                                    <div className="grid grid-cols-2 gap-3 mt-3">
                                    <div className="bg-white p-3 rounded shadow border border-gray-200">
                                        <p className="text-gray-500 text-sm">Wind Speed</p>
                                        <p className="text-2xl font-bold text-yellow-600 wind-speed-value">
                                        {currentTyphoonInfo.wind_speed_kph == null ? 'Unavailable' : `${currentTyphoonInfo.wind_speed_kph} kph`}
                                        </p>
                                    </div>
                                    <div className="bg-white p-3 rounded shadow border border-gray-200">
                                        <p className="text-gray-500 text-sm">Rainfall</p>
                                        <p className="text-2xl font-bold text-yellow-600 rainfall-value">
                                        {currentTyphoonInfo.rainfall_mm == null ? 'Unavailable' : `${currentTyphoonInfo.rainfall_mm} mm`}
                                        </p>
                                    </div>
                                    <div className="bg-white p-3 rounded shadow border border-gray-200">
                                        <p className="text-gray-500 text-sm">Signal Level</p>
                                        <p className="text-2xl font-bold text-yellow-600 signal-level-value">
                                        Not provided; check official advisories
                                        </p>
                                    </div>
                                    <div className="bg-white p-3 rounded shadow border border-gray-200">
                                        <p className="text-gray-500 text-sm">Last Updated</p>
                                        <p className="text-xl font-bold text-yellow-600">
                                        {new Date().toLocaleDateString()}
                                        </p>
                                    </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                    
                    <div className="grid grid-cols-1 lg:grid-cols-1 gap-6 mb-6">
                        {/* Tropical Cyclone Frequency Chart */}
                        <div className="bg-gray-50 p-4 rounded-lg">
                            <h2 className="text-lg font-semibold mb-4">Average Tropical Cyclone per Month ({selectedYear})</h2>
                            <div className="h-64">
                                <ResponsiveContainer width="100%" height="100%">
                                    <BarChart
                                    data={currentTyphoonData}
                                    margin={{ top: 5, right: 30, left: 20, bottom: 5 }}
                                    >
                                    <CartesianGrid strokeDasharray="3 3" />
                                    <XAxis dataKey="month" />
                                    <YAxis domain={[0, 4]} />
                                    <Tooltip />
                                    <Legend />
                                    <Bar dataKey="cyclone_frequency" name="Cyclone Frequency" fill="#FFBB28" />
                                    </BarChart>
                                </ResponsiveContainer>
                            </div>
                        </div>
                    </div>
                </div>
            )}
            
            {/* Common footer with emergency contacts */}
            <div className="mt-8 pt-4 border-t border-gray-200">
                <h2 className="text-lg font-semibold mb-3">Emergency Contacts</h2>
                <p className="text-gray-700">Emergency contact numbers have not been verified for this deployment. Confirm them with local authorities and add verified contacts before making this app public.</p>
            </div>
        </div>
    );
};

// Render the dashboard
ReactDOM.render(
    <EmergencyDashboard />,
    document.getElementById('dashboard-root')
);