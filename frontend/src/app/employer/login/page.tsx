import { redirect } from "next/navigation";

export default function EmployerLoginPage() {
  const lwdUrl = process.env.NEXT_PUBLIC_LWD_URL || "https://lwday.vercel.app";
  redirect(`${lwdUrl}/login`);
}
