-- Instagram/Facebook CDN image URLs routinely exceed 500 characters.
ALTER TABLE contents MODIFY thumbnail_url TEXT NULL, MODIFY content_url TEXT NOT NULL;
