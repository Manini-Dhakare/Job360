import fs from "fs";
import path from "path";
import crypto from "crypto";

const DATA_DIR = path.join(process.cwd(), ".data");
const DB_FILE = path.join(DATA_DIR, "auth-users.json");

interface StoredUser {
  user_id: string;
  full_name: string;
  email: string;
  phone?: string;
  privacy_policy_accepted?: boolean;
  employer_discoverable?: boolean;
  password_hash: string;
  salt: string;
  role: string;
  status: string;
  credits_balance: number;
  created_at: string;
  profile?: {
    target_role: string;
    yoe: number;
    location: string;
    remote_pref: string;
  };
}

function ensureDb(): StoredUser[] {
  if (!fs.existsSync(DATA_DIR)) {
    fs.mkdirSync(DATA_DIR, { recursive: true });
  }
  if (!fs.existsSync(DB_FILE)) {
    fs.writeFileSync(DB_FILE, JSON.stringify([]), "utf-8");
    return [];
  }
  try {
    const raw = fs.readFileSync(DB_FILE, "utf-8");
    return JSON.parse(raw) as StoredUser[];
  } catch {
    return [];
  }
}

function saveDb(users: StoredUser[]) {
  if (!fs.existsSync(DATA_DIR)) {
    fs.mkdirSync(DATA_DIR, { recursive: true });
  }
  fs.writeFileSync(DB_FILE, JSON.stringify(users, null, 2), "utf-8");
}

function hashPassword(password: string, salt: string): string {
  return crypto.pbkdf2Sync(password, salt, 10000, 64, "sha512").toString("hex");
}

export const LocalAuthService = {
  register(payload: {
    full_name: string;
    email: string;
    phone?: string;
    privacy_policy_accepted?: boolean;
    employer_discoverable?: boolean;
    password: string;
    confirm_password?: string;
    role?: string;
  }) {
    if (payload.confirm_password && payload.password !== payload.confirm_password) {
      throw new Error("Password and Confirm Password do not match.");
    }
    if (payload.password.length < 8) {
      throw new Error("Password must contain at least 8 characters");
    }

    const users = ensureDb();
    const normalizedEmail = payload.email.toLowerCase().trim();

    if (users.find((u) => u.email === normalizedEmail)) {
      throw new Error("An account with this email address already exists. Please sign in instead.");
    }

    const salt = crypto.randomBytes(16).toString("hex");
    const password_hash = hashPassword(payload.password, salt);
    const userId = "usr_" + crypto.randomBytes(8).toString("hex");

    const newUser: StoredUser = {
      user_id: userId,
      full_name: payload.full_name.trim(),
      email: normalizedEmail,
      phone: payload.phone?.trim() || undefined,
      privacy_policy_accepted: Boolean(payload.privacy_policy_accepted),
      employer_discoverable: Boolean(payload.employer_discoverable),
      password_hash,
      salt,
      role: payload.role || "CANDIDATE",
      status: "ACTIVE",
      credits_balance: 5,
      created_at: new Date().toISOString(),
      profile: {
        target_role: "",
        yoe: 0,
        location: "",
        remote_pref: "REMOTE",
      },
    };

    users.push(newUser);
    saveDb(users);

    const token = "jwt_" + Buffer.from(JSON.stringify({ sub: userId, email: normalizedEmail })).toString("base64");

    return {
      user: {
        user_id: newUser.user_id,
        full_name: newUser.full_name,
        email: newUser.email,
        role: newUser.role,
        status: newUser.status,
        credits_balance: 5,
        created_at: newUser.created_at,
      },
      access_token: token,
      token_type: "bearer",
    };
  },

  login(payload: { email: string; password: string }) {
    if (payload.password.length < 8) {
      throw new Error("Password must contain at least 8 characters");
    }

    const users = ensureDb();
    const normalizedEmail = payload.email.toLowerCase().trim();

    const user = users.find((u) => u.email === normalizedEmail);
    if (!user) {
      throw new Error("Invalid email or password. Please check your credentials.");
    }

    const testHash = hashPassword(payload.password, user.salt);
    if (testHash !== user.password_hash) {
      throw new Error("Invalid email or password. Please check your credentials.");
    }

    const token = "jwt_" + Buffer.from(JSON.stringify({ sub: user.user_id, email: user.email })).toString("base64");

    return {
      user: {
        user_id: user.user_id,
        full_name: user.full_name,
        email: user.email,
        role: user.role,
        status: user.status,
        credits_balance: user.credits_balance,
        created_at: user.created_at,
      },
      access_token: token,
      token_type: "bearer",
    };
  },

  getMe(token: string) {
    try {
      const cleanToken = token.replace("Bearer ", "").trim();
      const payloadStr = Buffer.from(cleanToken.replace("jwt_", ""), "base64").toString("utf-8");
      const { sub } = JSON.parse(payloadStr);

      const users = ensureDb();
      const user = users.find((u) => u.user_id === sub);
      if (!user) return null;

      return {
        user_id: user.user_id,
        full_name: user.full_name,
        email: user.email,
        role: user.role,
        status: user.status,
        credits_balance: user.credits_balance,
        created_at: user.created_at,
        profile: user.profile,
      };
    } catch {
      return null;
    }
  },

  completeOnboarding(token: string, profileData: { target_role: string; yoe: number; location: string; remote_pref: string }) {
    try {
      const cleanToken = token.replace("Bearer ", "").trim();
      const payloadStr = Buffer.from(cleanToken.replace("jwt_", ""), "base64").toString("utf-8");
      const { sub } = JSON.parse(payloadStr);

      const users = ensureDb();
      const user = users.find((u) => u.user_id === sub);
      if (user) {
        user.profile = { ...profileData };
        saveDb(users);
        return user.profile;
      }
      return null;
    } catch {
      return null;
    }
  },
};
