export type UserRole = "CANDIDATE" | "ADMIN";

export interface User {
  user_id: string;
  student_reg_id?: string | null;
  email: string;
  role: UserRole;
  status: "ACTIVE" | "INACTIVE" | "BANNED";
  created_at: string;
  headline?: string | null;
  target_role?: string | null;
  yoe?: number | null;
}

export interface CandidateProfile {
  profile_id: string;
  user_id: string;
  headline?: string;
  bio?: string;
  target_role?: string;
  yoe?: number;
  location?: string;
  remote_pref: "REMOTE" | "HYBRID" | "ONSITE";
}
