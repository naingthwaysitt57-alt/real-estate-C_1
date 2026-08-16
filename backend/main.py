from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Any

import psycopg2
import json

import os
import shutil
import jwt
import bcrypt
import cloudinary
import cloudinary.uploader

from dotenv import load_dotenv

from datetime import datetime, timedelta, timezone
from fastapi import Header

from fastapi import UploadFile, File, HTTPException, Header, Depends
from fastapi.staticfiles import StaticFiles

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

ENV_PATH = os.path.join(
    BASE_DIR,
    ".env"
)

# Load variables from .env
load_dotenv(
    dotenv_path=ENV_PATH,
    override=True
)


# =========================================================
# FASTAPI
# =========================================================

app = FastAPI(
    title="Real Estate API"
)


# =========================================================
# CORS
# =========================================================

FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    "http://127.0.0.1:5500"
)

ALLOWED_ORIGINS = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
]

if FRONTEND_URL not in ALLOWED_ORIGINS:
    ALLOWED_ORIGINS.append(FRONTEND_URL)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================================================
# ADMIN AUTH CONFIG
# =========================================================

ADMIN_USERNAME = os.getenv(
    "ADMIN_USERNAME",
    "admin"
)

ADMIN_PASSWORD = os.getenv(
    "ADMIN_PASSWORD"
)

JWT_SECRET = os.getenv(
    "JWT_SECRET"
)

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 8
BACKEND_URL = os.getenv(
    "BACKEND_URL",
    "http://127.0.0.1:8000"
).rstrip("/")
UPLOAD_DIR = "uploads"


if not ADMIN_PASSWORD:
    raise RuntimeError(
        "ADMIN_PASSWORD is missing in .env"
    )

if not JWT_SECRET:
    raise RuntimeError(
        "JWT_SECRET is missing in .env"
    )


ADMIN_PASSWORD_HASH = bcrypt.hashpw(
    ADMIN_PASSWORD.encode("utf-8"),
    bcrypt.gensalt()
)


os.makedirs(
    UPLOAD_DIR,
    exist_ok=True
)


app.mount(
    "/uploads",
    StaticFiles(directory=UPLOAD_DIR),
    name="uploads"
)

# =========================================================
# DATABASE CONFIG
# =========================================================

DATABASE_URL = os.getenv("DATABASE_URL")

BACKEND_URL = os.getenv(
    "BACKEND_URL",
    "http://127.0.0.1:8000"
)
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True
)

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "database": os.getenv("DB_NAME", "real_estate"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD"),
}


def get_connection():

    # Render / Online PostgreSQL
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL)

    # Local PostgreSQL
    if not DB_CONFIG["password"]:
        raise RuntimeError(
            "DB_PASSWORD is missing in .env"
        )

    return psycopg2.connect(**DB_CONFIG)


# =========================================================
# MODELS
# =========================================================
class AdminLogin(BaseModel):
    username: str
    password: str
class PropertyUpdate(BaseModel):
    title: Optional[str] = None
    property_type: Optional[str] = None
    status: Optional[str] = None
    price: Optional[float] = None
    area_sqft: Optional[float] = None
    length_ft: Optional[float] = None
    width_ft: Optional[float] = None
    ward: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    description: Optional[str] = None
    geometry: Optional[Any] = None


class PropertyCreate(BaseModel):
    property_id: str
    title: Optional[str] = None
    property_type: Optional[str] = None
    status: Optional[str] = "Available"
    price: Optional[float] = None
    area_sqft: Optional[float] = None
    length_ft: Optional[float] = None
    width_ft: Optional[float] = None
    ward: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    description: Optional[str] = None
    geometry: Any


# =========================================================
# HOME
# =========================================================

@app.get("/")
def home():
    return {
        "message": "Real Estate API is running"
    }


# =========================================================
# ADMIN LOGIN
# =========================================================

@app.post("/admin/login")
def admin_login(data: AdminLogin):

    if data.username != ADMIN_USERNAME:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password."
        )

    password_ok = bcrypt.checkpw(
        data.password.encode("utf-8"),
        ADMIN_PASSWORD_HASH
    )

    if not password_ok:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password."
        )

    expire_time = (
        datetime.now(timezone.utc)
        + timedelta(hours=JWT_EXPIRE_HOURS)
    )

    token = jwt.encode(
        {
            "sub": data.username,
            "exp": expire_time
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM
    )

    return {
        "success": True,
        "access_token": token,
        "token_type": "bearer"
    }
# =========================================================
# VERIFY ADMIN TOKEN
# =========================================================

def verify_admin_token(
    authorization: str = Header(None)
):

    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Admin login required."
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization header."
        )

    token = authorization.split(
        " ",
        1
    )[1]

    try:

        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM]
        )

        username = payload.get("sub")

        if username != ADMIN_USERNAME:
            raise HTTPException(
                status_code=401,
                detail="Invalid admin token."
            )

        return username

    except jwt.ExpiredSignatureError:

        raise HTTPException(
            status_code=401,
            detail="Admin session expired. Please login again."
        )

    except jwt.InvalidTokenError:

        raise HTTPException(
            status_code=401,
            detail="Invalid admin token."
        )
# =========================================================
# GET AVAILABLE PROPERTIES + MEDIA
# =========================================================

@app.get("/properties")
def get_properties():

    conn = get_connection()
    cursor = conn.cursor()

    try:

        cursor.execute(
            """
            SELECT
                id,
                property_id,
                title,
                property_type,
                status,
                price,
                area_sqft,
                length_ft,
                width_ft,
                ward,
                address,
                phone,
                description,
                photo_url,
                ST_AsGeoJSON(geom)
            FROM properties
            WHERE status IN ('Available', 'Reserved', 'Sold')
            ORDER BY property_id;
            """
        )

        rows = cursor.fetchall()

        features = []

        for row in rows:

            property_id = row[1]

            geometry = (
                json.loads(row[14])
                if row[14] is not None
                else None
            )

            cursor.execute(
                """
                SELECT
                    id,
                    media_type,
                    media_url,
                    sort_order
                FROM property_media
                WHERE property_id = %s
                ORDER BY sort_order ASC, id ASC;
                """,
                (property_id,)
            )

            media_rows = cursor.fetchall()

            media = []

            for media_row in media_rows:

                media.append(
                    {
                        "id": media_row[0],
                        "type": media_row[1],
                        "url": media_row[2],
                        "sort_order": media_row[3],
                    }
                )

            feature = {

                "type": "Feature",

                "geometry": geometry,

                "properties": {

                    "id": row[0],

                    "Property_ID": row[1],

                    "Title": row[2],

                    "Property_Type": row[3],

                    "Status": row[4],

                    "Price": (
                        float(row[5])
                        if row[5] is not None
                        else None
                    ),

                    "Area_sqft": (
                        float(row[6])
                        if row[6] is not None
                        else None
                    ),

                    "Length_ft": (
                        float(row[7])
                        if row[7] is not None
                        else None
                    ),

                    "Width_ft": (
                        float(row[8])
                        if row[8] is not None
                        else None
                    ),

                    "Ward": row[9],

                    "Address": row[10],

                    "Phone": row[11],

                    "Description": row[12],

                    "Photo_URL": row[13],

                    "Media": media
                }
            }

            features.append(feature)

        return {
            "type": "FeatureCollection",
            "features": features
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

    finally:

        cursor.close()
        conn.close()
# =========================================================
# GET ALL PROPERTIES FOR ADMIN
# Includes Available / Reserved / Sold / Hidden
# =========================================================

@app.get("/admin/properties")
def get_all_properties(
    admin: str = Depends(verify_admin_token)
):

    conn = get_connection()
    cursor = conn.cursor()

    try:

        cursor.execute(
            """
            SELECT
                id,
                property_id,
                title,
                property_type,
                status,
                price,
                area_sqft,
                length_ft,
                width_ft,
                ward,
                address,
                phone,
                description,
                photo_url,
                ST_AsGeoJSON(geom)
            FROM properties
            ORDER BY property_id;
            """
        )

        rows = cursor.fetchall()

        features = []

        for row in rows:

            geometry = (
                json.loads(row[14])
                if row[14] is not None
                else None
            )

            feature = {

                "type": "Feature",

                "geometry": geometry,

                "properties": {

                    "id": row[0],

                    "Property_ID": row[1],

                    "Title": row[2],

                    "Property_Type": row[3],

                    "Status": row[4],

                    "Price": (
                        float(row[5])
                        if row[5] is not None
                        else None
                    ),

                    "Area_sqft": (
                        float(row[6])
                        if row[6] is not None
                        else None
                    ),

                    "Length_ft": (
                        float(row[7])
                        if row[7] is not None
                        else None
                    ),

                    "Width_ft": (
                        float(row[8])
                        if row[8] is not None
                        else None
                    ),

                    "Ward": row[9],

                    "Address": row[10],

                    "Phone": row[11],

                    "Description": row[12],

                    "Photo_URL": row[13]

                }

            }

            features.append(
                feature
            )

        return {
            "type": "FeatureCollection",
            "features": features
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

    finally:

        cursor.close()
        conn.close()

    return {
        "type": "FeatureCollection",
        "features": features
    }
        
# =========================================================
# CREATE PROPERTY
# =========================================================

@app.post("/properties")
def create_property(
    data: PropertyCreate,
    admin: str = Depends(verify_admin_token)
):

    conn = get_connection()
    cursor = conn.cursor()

    geometry_json = json.dumps(data.geometry)

    try:

        cursor.execute(
            """
            INSERT INTO properties
            (
                property_id,
                title,
                property_type,
                status,
                price,
                area_sqft,
                length_ft,
                width_ft,
                ward,
                address,
                phone,
                description,
                geom
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                ST_SetSRID(
                    ST_GeomFromGeoJSON(%s),
                    4326
                )
            )
            RETURNING id;
            """,
            (
                data.property_id,
                data.title,
                data.property_type,
                data.status,
                data.price,
                data.area_sqft,
                data.length_ft,
                data.width_ft,
                data.ward,
                data.address,
                data.phone,
                data.description,
                geometry_json,
            ),
        )

        new_id = cursor.fetchone()[0]

        conn.commit()

        return {
            "success": True,
            "message": "Property created successfully",
            "id": new_id,
        }

    except Exception as error:

        conn.rollback()

        return {
            "success": False,
            "message": str(error),
        }

    finally:

        cursor.close()
        conn.close()


# =========================================================
# UPDATE PROPERTY + POLYGON
# =========================================================

@app.put("/properties/{property_id}")
def update_property(
    property_id: str,
    data: PropertyUpdate,
    admin: str = Depends(verify_admin_token)
):

    conn = get_connection()
    cursor = conn.cursor()

    geometry_json = (
        json.dumps(data.geometry)
        if data.geometry is not None
        else None
    )

    try:

        cursor.execute(
            """
            UPDATE properties
            SET
                title = %s,
                property_type = %s,
                status = %s,
                price = %s,
                area_sqft = %s,
                length_ft = %s,
                width_ft = %s,
                ward = %s,
                address = %s,
                phone = %s,
                description = %s,

                geom = CASE
                    WHEN %s IS NOT NULL
                    THEN ST_SetSRID(
                        ST_GeomFromGeoJSON(%s),
                        4326
                    )
                    ELSE geom
                END,

                updated_at = CURRENT_TIMESTAMP

            WHERE property_id = %s

            RETURNING id;
            """,
            (
                data.title,
                data.property_type,
                data.status,
                data.price,
                data.area_sqft,
                data.length_ft,
                data.width_ft,
                data.ward,
                data.address,
                data.phone,
                data.description,
                geometry_json,
                geometry_json,
                property_id,
            ),
        )

        result = cursor.fetchone()

        if result is None:

            conn.rollback()

            return {
                "success": False,
                "message": "Property not found",
            }

        conn.commit()

        return {
            "success": True,
            "message": "Property and boundary updated successfully",
        }

    except Exception as error:

        conn.rollback()

        return {
            "success": False,
            "message": str(error),
        }

    finally:

        cursor.close()
        conn.close()
        # =========================================================
# UPLOAD PROPERTY PHOTO
# =========================================================

@app.post("/properties/{property_id}/photo")
async def upload_property_photo(
    property_id: str,
    file: UploadFile = File(...)
):

    # Allow image files only
    allowed_types = [
        "image/jpeg",
        "image/png",
        "image/webp"
    ]

    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Only JPG, PNG and WEBP images are allowed."
        )

    # Upload image directly to Cloudinary
upload_result = cloudinary.uploader.upload(
    file.file,
    folder="real_estate/properties",
    public_id=property_id,
    overwrite=True,
    resource_type="image"
)

# Cloudinary HTTPS URL
photo_url = upload_result["secure_url"]

    conn = get_connection()
    cursor = conn.cursor()

    try:

        cursor.execute(
            """
            UPDATE properties
            SET
                photo_url = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE property_id = %s
            RETURNING id;
            """,
            (
                photo_url,
                property_id
            )
        )

        result = cursor.fetchone()

        if result is None:

            conn.rollback()

            # Remove uploaded file if property does not exist
            if os.path.exists(file_path):
                os.remove(file_path)

            raise HTTPException(
                status_code=404,
                detail="Property not found."
            )

        conn.commit()

        return {
            "success": True,
            "message": "Photo uploaded successfully",
            "photo_url": photo_url
        }

    except HTTPException:
        raise

    except Exception as error:

        conn.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

    finally:

        cursor.close()
        conn.close()
        # =========================================================
# UPLOAD MULTIPLE PHOTOS + VIDEOS
# =========================================================

@app.post("/properties/{property_id}/media")
async def upload_property_media(
    property_id: str,
    files: list[UploadFile] = File(...),
    admin: str = Depends(verify_admin_token)
):

    allowed_types = {
        "image/jpeg": "photo",
        "image/png": "photo",
        "image/webp": "photo",
        "video/mp4": "video",
        "video/webm": "video",
        "video/quicktime": "video"
    }

    conn = get_connection()
    cursor = conn.cursor()

    uploaded_media = []

    try:

        # Property ရှိ/မရှိ အရင်စစ်မယ်
        cursor.execute(
            """
            SELECT id
            FROM properties
            WHERE property_id = %s;
            """,
            (property_id,)
        )

        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Property not found."
            )

        # File တစ်ခုချင်းစီကို save
        for index, file in enumerate(files):

            if file.content_type not in allowed_types:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported file type: {file.content_type}"
                )

            media_type = allowed_types[file.content_type]

            extension = os.path.splitext(
                file.filename
            )[1].lower()

            # Filename မတူအောင် timestamp သုံးမယ်
            import time

            filename = (
                f"{property_id}_"
                f"{int(time.time() * 1000)}_"
                f"{index}"
                f"{extension}"
            )

            file_path = os.path.join(
                UPLOAD_DIR,
                filename
            )

            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(
                    file.file,
                    buffer
                )

            media_url = (
    f"{BACKEND_URL}/uploads/{filename}"
)

            cursor.execute(
                """
                INSERT INTO property_media
                (
                    property_id,
                    media_type,
                    media_url,
                    sort_order
                )
                VALUES
                (
                    %s,
                    %s,
                    %s,
                    %s
                )
                RETURNING id;
                """,
                (
                    property_id,
                    media_type,
                    media_url,
                    index
                )
            )

            media_id = cursor.fetchone()[0]

            uploaded_media.append(
                {
                    "id": media_id,
                    "type": media_type,
                    "url": media_url
                }
            )

        conn.commit()

        return {
            "success": True,
            "message": "Media uploaded successfully",
            "media": uploaded_media
        }

    except HTTPException:

        conn.rollback()
        raise

    except Exception as error:

        conn.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

    finally:

        cursor.close()
        conn.close()
        # =========================================================
# GET MEDIA FOR ONE PROPERTY
# =========================================================

@app.get("/properties/{property_id}/media")
def get_property_media(property_id: str):

    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            SELECT
                id,
                media_type,
                media_url,
                sort_order
            FROM property_media
            WHERE property_id = %s
            ORDER BY sort_order ASC, id ASC;
            """,
            (property_id,)
        )

        rows = cursor.fetchall()

        media = []

        for row in rows:
            media.append({
                "id": row[0],
                "type": row[1],
                "url": row[2],
                "sort_order": row[3]
            })

        return {
            "success": True,
            "property_id": property_id,
            "media": media
        }

    finally:
        cursor.close()
        conn.close()
        # =========================================================
# DELETE ONE MEDIA FILE
# =========================================================

@app.delete("/media/{media_id}")
def delete_media(
    media_id: int,
    admin: str = Depends(verify_admin_token)
):

    conn = get_connection()
    cursor = conn.cursor()

    try:

        # 1. Get media row first
        cursor.execute(
            """
            SELECT
                media_url
            FROM property_media
            WHERE id = %s;
            """,
            (media_id,)
        )

        row = cursor.fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Media not found."
            )

        media_url = row[0]

        # 2. Delete database row
        cursor.execute(
            """
            DELETE FROM property_media
            WHERE id = %s;
            """,
            (media_id,)
        )

        conn.commit()

        # 3. Delete actual file from uploads folder
        filename = os.path.basename(media_url)

        file_path = os.path.join(
            UPLOAD_DIR,
            filename
        )

        if os.path.exists(file_path):
            os.remove(file_path)

        return {
            "success": True,
            "message": "Media deleted successfully"
        }

    except HTTPException:
        conn.rollback()
        raise

    except Exception as error:

        conn.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

    finally:

        cursor.close()
        conn.close()
        # =========================================================
# DELETE PROPERTY COMPLETELY
# =========================================================

@app.delete("/properties/{property_id}")
def delete_property(
    property_id: str,
    admin: str = Depends(verify_admin_token)
):
    conn = get_connection()
    cursor = conn.cursor()

    try:

        # -----------------------------------------
        # 1. Property ရှိ/မရှိ + old photo ရယူ
        # -----------------------------------------

        cursor.execute(
            """
            SELECT
                photo_url
            FROM properties
            WHERE property_id = %s;
            """,
            (property_id,)
        )

        property_row = cursor.fetchone()

        if property_row is None:

            raise HTTPException(
                status_code=404,
                detail="Property not found."
            )

        old_photo_url = property_row[0]


        # -----------------------------------------
        # 2. Multiple media file URLs ရယူ
        # -----------------------------------------

        cursor.execute(
            """
            SELECT media_url
            FROM property_media
            WHERE property_id = %s;
            """,
            (property_id,)
        )

        media_rows = cursor.fetchall()

        media_urls = [
            row[0]
            for row in media_rows
            if row[0]
        ]


        # -----------------------------------------
        # 3. Property delete
        #
        # property_media FK မှာ ON DELETE CASCADE
        # ရှိတာကြောင့် media database rows
        # အလိုအလျောက်ဖျက်သွားမယ်
        # -----------------------------------------

        cursor.execute(
            """
            DELETE FROM properties
            WHERE property_id = %s
            RETURNING id;
            """,
            (property_id,)
        )

        deleted = cursor.fetchone()

        if deleted is None:

            raise HTTPException(
                status_code=404,
                detail="Property not found."
            )


        conn.commit()


        # -----------------------------------------
        # 4. Multiple uploaded media files ဖျက်
        # -----------------------------------------

        for media_url in media_urls:

            filename = os.path.basename(
                media_url
            )

            file_path = os.path.join(
                UPLOAD_DIR,
                filename
            )

            if os.path.exists(file_path):

                try:
                    os.remove(file_path)
                except Exception as file_error:
                    print(
                        "Media file delete warning:",
                        file_error
                    )


        # -----------------------------------------
        # 5. Old single photo file ဖျက်
        # -----------------------------------------

        if old_photo_url:

            old_filename = os.path.basename(
                old_photo_url
            )

            old_file_path = os.path.join(
                UPLOAD_DIR,
                old_filename
            )

            if os.path.exists(old_file_path):

                try:
                    os.remove(
                        old_file_path
                    )
                except Exception as file_error:
                    print(
                        "Old photo delete warning:",
                        file_error
                    )


        return {
            "success": True,
            "message": (
                f"{property_id} deleted successfully."
            )
        }


    except HTTPException:

        conn.rollback()
        raise


    except Exception as error:

        conn.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


    finally:

        cursor.close()
        conn.close()