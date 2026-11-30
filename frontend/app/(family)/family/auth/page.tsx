"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function FamilyAuthRedirectPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/family/login");
  }, [router]);
  return null;
}
