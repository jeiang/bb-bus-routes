//! MapKit JS tokens: an ES256 JWT signed with the Maps private key.

use std::path::PathBuf;

use jsonwebtoken::{encode, Algorithm, EncodingKey, Header};
use serde::Serialize;

pub struct MapsConfig {
    pub team_id: String,
    pub key_id: String,
    pub key_path: PathBuf,
    pub origin: Option<String>,
}

impl MapsConfig {
    pub fn from_env() -> MapsConfig {
        let env = |name: &str, fallback: &str| std::env::var(name).unwrap_or_else(|_| fallback.to_string());
        MapsConfig {
            team_id: env("MAPKIT_TEAM_ID", ""),
            key_id: env("MAPKIT_KEY_ID", ""),
            key_path: PathBuf::from(env("MAPKIT_KEY", "")),
            origin: std::env::var("MAPKIT_ORIGIN").ok(),
        }
    }
}

#[derive(Serialize)]
struct Claims {
    iss: String,
    iat: u64,
    exp: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    origin: Option<String>,
}

pub fn mint(config: &MapsConfig, origin: Option<&str>) -> Result<serde_json::Value, String> {
    if config.team_id.is_empty() || config.key_id.is_empty() || config.key_path.as_os_str().is_empty() {
        return Err("MAPKIT_TEAM_ID, MAPKIT_KEY_ID and MAPKIT_KEY must be set".into());
    }
    let pem = std::fs::read(&config.key_path).map_err(|e| format!("reading the Maps key: {e}"))?;
    let key = EncodingKey::from_ec_pem(&pem).map_err(|e| format!("reading the Maps key: {e}"))?;

    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|e| e.to_string())?
        .as_secs();
    let claims = Claims {
        iss: config.team_id.clone(),
        iat: now,
        exp: now + 30 * 60,
        origin: origin.map(|value| value.to_string()),
    };
    let mut header = Header::new(Algorithm::ES256);
    header.kid = Some(config.key_id.clone());
    let token = encode(&header, &claims, &key).map_err(|e| format!("signing the token: {e}"))?;
    Ok(serde_json::json!({ "token": token, "expires": claims.exp }))
}
