// Create Map
const map = L.map("map").setView([16.8409, 96.1735], 12);


// OpenStreetMap
const osm = L.tileLayer(
    "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    {
        maxZoom: 19,
        attribution: "© OpenStreetMap contributors"
    }
);


// Satellite
const satellite = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    {
        maxZoom: 19,
        attribution: "Esri World Imagery"
    }
);


// Terrain
const terrain = L.tileLayer(
    "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    {
        maxZoom: 17,
        attribution: "OpenTopoMap"
    }
);


// Default Map
osm.addTo(map);


// Basemap Switcher
const baseMaps = {
    "Satellite": satellite,
    "OpenStreetMap": osm,
    "Terrain": terrain
};

L.control.layers(baseMaps).addTo(map);


// Refresh map size
setTimeout(function () {
    map.invalidateSize();
}, 300);
// ==========================================
// LOAD PROPERTIES FROM API
// ==========================================

const BACKEND_URL =
    "https://real-estate-web-app-gniq.onrender.com/";

const API_URL =
    `${BACKEND_URL}/properties`;

fetch(API_URL)
    .then(response => response.json())
    .then(data => {

        const propertyLayer = L.geoJSON(data, {

            style: function (feature) {

                return {
                    color: "#ff0000",
                    weight: 2,
                    fillOpacity: 0.35
                };

            },

            onEachFeature: function (feature, layer) {

                const p = feature.properties;

                // ------------------------------------------
                // PHOTO
                // ------------------------------------------

                let photoHTML = "";

                if (p.Photo_URL) {

                    photoHTML = `
                        <img
                            src="${p.Photo_URL}"
                            alt="${p.Property_ID}"
                            style="
                                width:100%;
                                height:180px;
                                object-fit:cover;
                                border-radius:8px;
                                margin-bottom:10px;
                            "
                        >
                    `;

                }


                // ------------------------------------------
                // POPUP
                // ------------------------------------------

                const popupContent = `

                    <div style="
                        width:260px;
                        font-family:Arial,sans-serif;
                    ">

                        ${photoHTML}

                        <h3 style="
                            margin:0 0 10px 0;
                        ">
                            ${p.Title || "Property"}
                        </h3>

                        <b>Property ID:</b>
                        ${p.Property_ID || "-"}
                        <br>

                        <b>Type:</b>
                        ${p.Property_Type || "-"}
                        <br>

                        <b>Status:</b>
                        ${p.Status || "-"}
                        <br>

                        <b>Price:</b>
                        ${
                            p.Price
                                ? Number(p.Price).toLocaleString()
                                : "-"
                        } MMK
                        <br>

                        <b>Area:</b>
                        ${p.Area_sqft || "-"} sq.ft
                        <br>

                        <b>Ward:</b>
                        ${p.Ward || "-"}
                        <br>

                        <b>Address:</b>
                        ${p.Address || "-"}
                        <br>

                        <b>Phone:</b>
                        ${p.Phone || "-"}

                        ${
                            p.Description
                                ? `
                                    <hr>
                                    ${p.Description}
                                  `
                                : ""
                        }

                    </div>
                `;

                layer.bindPopup(
                    popupContent,
                    {
                        maxWidth: 300
                    }
                );


                // ------------------------------------------
                // PROPERTY ID LABEL
                // ------------------------------------------

                layer.bindTooltip(
                    p.Property_ID || "",
                    {
                        permanent: true,
                        direction: "center",
                        className: "property-label"
                    }
                );

            }

        }).addTo(map);


        // Zoom map to properties
        if (propertyLayer.getBounds().isValid()) {

            map.fitBounds(
                propertyLayer.getBounds(),
                {
                    padding: [30, 30]
                }
            );

        }

    })

    .catch(error => {

        console.error(
            "Property API Error:",
            error
        );

    });