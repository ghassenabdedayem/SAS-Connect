import { Redirect } from "expo-router";

import { Loading } from "../src/components/ui";
import { useAuth } from "../src/store/auth";

export default function Index() {
  const { hydrated, accessToken } = useAuth();
  if (!hydrated) return <Loading />;
  return <Redirect href={accessToken ? "/(app)" : "/(auth)/login"} />;
}
