import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, getMe } from "./api";
import type { Me } from "./types";

/** Who is signed in. Sends others to the start page, so a page can trust that there is an account. */
export function useMe() {
  const router = useRouter();
  const [me, setMe] = useState<Me>();
  const [error, setError] = useState("");
  useEffect(() => {
    getMe().then(
      (user) => (user.shop ? setMe(user) : router.replace("/check")),
      (problem: ApiError) => (problem.status === 401 ? router.replace("/check") : setError(problem.message)),
    );
  }, [router]);
  return { me, error };
}
