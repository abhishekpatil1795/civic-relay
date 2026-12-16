function locate(button) {
  const lat = $("lat"), lon = $("lon"), message = $("geoStatus");
  if (!navigator.geolocation) {
    message.textContent = "Location unavailable. Enter coordinates manually.";
    return;
  }
  button.disabled = true;
  message.textContent = "Locating…";
  navigator.geolocation.getCurrentPosition(({coords}) => {
    lat.value = coords.latitude.toFixed(6);
    lon.value = coords.longitude.toFixed(6);
    message.textContent = "Location added. Check the coordinates before submitting.";
    button.disabled = false;
  }, () => {
    message.textContent = "Could not get location. Allow access or enter coordinates manually.";
    button.disabled = false;
  }, {timeout: 10000, maximumAge: 30000});
}

let caseMap, markers, positions;
function toggleMap() {
  const panel = $("mapPanel");
  panel.hidden = !panel.hidden;
  $("mapToggle").setAttribute("aria-expanded", String(!panel.hidden));
  if (!panel.hidden) drawMap();
}
function drawMap() {
  if ($("mapPanel").hidden) return;
  if (!caseMap) {
    caseMap = L.map("map").setView([18.52,73.85],12);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
    }).on("tileerror", () => {
      $("mapInfo").textContent = "Street tiles unavailable. Reports remain accessible in the list.";
    }).addTo(caseMap);
    markers = L.layerGroup().addTo(caseMap);
  }
  caseMap.invalidateSize();
  const signature = JSON.stringify(items.map(x => [x.id,x.lat,x.lon,x.urgency]));
  if (positions === signature) return;
  positions = signature;
  markers.clearLayers();
  $("mapInfo").textContent = items.length ? "Locations on this page · Select a pin to open a report" : "No locations match the filters.";
  const groups = new Map();
  for (const x of items) {
    const point = [x.lat, x.lon].join(",");
    if (!groups.has(point)) groups.set(point, []);
    groups.get(point).push(x);
  }
  for (const group of groups.values()) {
    const {lat,lon} = group[0];
    const high = group.some(x => x.urgency === "High");
    const pin = L.marker([lat,lon], {
      title: group.length === 1 ? "Complaint #" + group[0].id : group.length + " reports",
      icon: L.divIcon({className:"pin" + (high ? " critical" : ""), iconSize:[32,32],html: String(group.length)})
    }).addTo(markers);
    if (group.length === 1) pin.on("click", () => show(group[0].id));
    else {
      const list = document.createElement("div");
      for (const x of group) {
        const button = document.createElement("button");
        button.textContent = "#" + x.id + " · " + (x.category || x.status);
        button.onclick = () => show(x.id);
        list.append(button);
      }
      pin.bindPopup(list, {maxHeight:180});
    }
  }
  if (items.length) caseMap.fitBounds(items.map(x => [x.lat,x.lon]),{padding:[30,30],maxZoom:16});
}
