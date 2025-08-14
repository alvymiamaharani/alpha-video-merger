from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
import boto3
import os
import tempfile
from moviepy import ImageSequenceClip
from botocore.client import Config
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- MinIO ----------
MINIO_ENDPOINT = os.getenv("S3_MINIO_ENDPOINT", "http://ip_addr:9000")
MINIO_ACCESS_KEY = os.getenv("S3_MINIO_ACCESS_KEY", "alphaadmin")
MINIO_SECRET_KEY = os.getenv("S3_MINIO_SECRET_KEY", "@lpha2025")
BUCKET = os.getenv("S3_MINIO_BUCKET", "proctoring")

s3 = boto3.client(
    "s3",
    endpoint_url=MINIO_ENDPOINT,
    aws_access_key_id=MINIO_ACCESS_KEY,
    aws_secret_access_key=MINIO_SECRET_KEY,
    config=Config(signature_version="s3v4"),
    region_name="ap-southeast-1",
)

# ---------- FastAPI ----------
app = FastAPI()


class MergeRequest(BaseModel):
    room_name: str


def process_merge(room_name: str):
    """
    Background task to merge all .jpg images from MinIO/{room_name}/images/
    into MinIO/{room_name}/video/{room_name}.mp4
    """
    prefix = f"{room_name}/images/"
    try:
        resp = s3.list_objects_v2(Bucket=BUCKET, Prefix=prefix)
        if "Contents" not in resp:
            logger.warning(f"No images found for room: {room_name}")
            return

        # Sort images chronologically
        contents = sorted(resp["Contents"], key=lambda x: x["LastModified"])
        image_files = []

        with tempfile.TemporaryDirectory() as tmpdir:
            # Download each .jpg
            for obj in contents:
                key = obj["Key"]
                if key.endswith(".jpg"):
                    local_path = os.path.join(tmpdir, os.path.basename(key))
                    s3.download_file(BUCKET, key, local_path)
                    image_files.append(local_path)

            if not image_files:
                logger.warning(f"No .jpg files found for room: {room_name}")
                return

            # Build video
            clip = ImageSequenceClip(image_files, fps=2)
            video_name = f"{room_name}.mp4"
            output_path = os.path.join(tmpdir, video_name)
            clip.write_videofile(output_path, codec="libx264", audio=False)

            # Upload to MinIO
            video_key = f"{room_name}/video/{video_name}"
            s3.upload_file(output_path, BUCKET, video_key)

            logger.info(
                f"Video merged and uploaded successfully for room: {room_name}")

    except Exception as e:
        logger.error(f"Error processing merge for room {room_name}: {str(e)}")


@app.post("/merge-video")
def merge_video(req: MergeRequest, background_tasks: BackgroundTasks):
    """
    Schedule the merge of all .jpg images from MinIO/{room_name}/images/
    into MinIO/{room_name}/video/{room_name}.mp4 in the background.
    """
    background_tasks.add_task(process_merge, req.room_name)
    return {"message": "Merge process started in the background"}
