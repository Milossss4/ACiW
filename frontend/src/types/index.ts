export interface UserProfile {
  id: string;
  username: string;
  email?: string | null;
  display_name: string;
  avatar_url?: string | null;
  bio?: string | null;
  followers_count: number;
  following_count: number;
  is_followed_by_me: boolean;
  created_at: string;
}

export interface Exercise {
  id: string;
  name: string;
  muscle_group: string;
  equipment?: string | null;
  description?: string | null;
  is_system: boolean;
}

export interface PlanDayExercise {
  id?: string;
  exercise_id: string;
  exercise_name?: string;
  muscle_group?: string;
  exercise_order: number;
  target_sets: number;
  target_reps_min: number;
  target_reps_max: number;
  rest_seconds?: number | null;
  notes?: string | null;
}

export interface PlanDay {
  id?: string;
  day_order: number;
  name: string;
  notes?: string | null;
  exercises: PlanDayExercise[];
}

export interface WorkoutPlan {
  id: string;
  author_id: string;
  title: string;
  description?: string | null;
  difficulty?: "beginner" | "intermediate" | "advanced" | null;
  visibility: "PRIVATE" | "PUBLIC";
  source_plan_id?: string | null;
  clone_count: number;
  version: number;
  days: PlanDay[];
  created_at: string;
  updated_at: string;
}

export interface WorkoutSet {
  id: string;
  set_number: number;
  set_type: "WARMUP" | "WORKING" | "DROPSET" | "FAILURE";
  reps: number;
  weight_kg: number;
  rpe?: number | null;
  is_completed: boolean;
  is_pr: boolean;
  notes?: string | null;
  logged_at: string;
}

export interface SessionExercise {
  id: string;
  exercise_id: string;
  exercise_name: string;
  muscle_group?: string | null;
  exercise_order: number;
  notes?: string | null;
  sets: WorkoutSet[];
}

export interface PersonalRecord {
  id: string;
  exercise_id: string;
  exercise_name_snapshot: string;
  record_type: string;
  value: number;
  weight_kg: number;
  reps: number;
  achieved_at: string;
}

export interface WorkoutSession {
  id: string;
  user_id: string;
  plan_id?: string | null;
  plan_day_id?: string | null;
  title: string;
  status: "IN_PROGRESS" | "COMPLETED" | "CANCELLED";
  started_at: string;
  completed_at?: string | null;
  duration_seconds?: number | null;
  total_volume_kg: number;
  total_sets: number;
  pr_count: number;
  is_public: boolean;
  notes?: string | null;
  exercises: SessionExercise[];
  new_prs?: PersonalRecord[];
}

export interface ExerciseHistoryEntry {
  session_id: string;
  session_title: string;
  completed_at: string;
  sets: WorkoutSet[];
}

export interface BodyMeasurement {
  id: string;
  measured_at: string;
  weight_kg?: number | null;
  chest_cm?: number | null;
  biceps_cm?: number | null;
  waist_cm?: number | null;
  thigh_cm?: number | null;
  calf_cm?: number | null;
  notes?: string | null;
}

export interface MetricTrends {
  range: string;
  points: BodyMeasurement[];
  weight_delta_kg?: number | null;
  waist_delta_cm?: number | null;
  chest_delta_cm?: number | null;
  biceps_delta_cm?: number | null;
}

export interface AuthorBrief {
  user_id: string;
  username: string;
  display_name: string;
  avatar_url?: string | null;
}

export interface FeedPost {
  id: string;
  post_type: "WORKOUT_PLAN" | "WORKOUT_SESSION";
  source_id: string;
  author: AuthorBrief;
  title: string;
  caption?: string | null;
  payload: Record<string, unknown>;
  likes_count: number;
  comments_count: number;
  is_liked_by_me: boolean;
  published_at: string;
}

export interface FeedComment {
  id: string;
  post_id: string;
  author: AuthorBrief;
  content: string;
  created_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
