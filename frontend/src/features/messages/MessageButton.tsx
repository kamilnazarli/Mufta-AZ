import { useState } from "react";
import { MessageCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import type { ComponentProps } from "react";
import { useAuth } from "@/features/accounts/authContext";
import { describeRepairError } from "@/features/repairs/errors";
import { useToast } from "@/shared/ui/toastContext";

import { messagesApi } from "./api";
import type { ConversationTarget } from "./api";

/** Opens (or starts) the conversation with a garage or a community author. Visitors are sent to log in. */
export function MessageButton({
  target,
  label,
  ...buttonProps
}: { target: ConversationTarget; label?: string } & Omit<ComponentProps<typeof Button>, "onClick">) {
  const { t } = useTranslation();
  const text = label ?? t("Message");
  const { state } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [pending, setPending] = useState(false);

  if (state.status !== "authenticated") {
    return (
      <Button asChild variant="outline" {...buttonProps}>
        <Link to="/login">
          <MessageCircle aria-hidden="true" data-icon="inline-start" />
          {text}
        </Link>
      </Button>
    );
  }

  async function open() {
    setPending(true);
    try {
      const conversation = await messagesApi.start(target);
      void navigate(`/messages/${conversation.id}`);
    } catch (err) {
      toast({ title: t("Could not open the conversation"), description: describeRepairError(err), tone: "error" });
      setPending(false);
    }
  }

  return (
    <Button variant="outline" disabled={pending} onClick={() => void open()} {...buttonProps}>
      <MessageCircle aria-hidden="true" data-icon="inline-start" />
      {text}
    </Button>
  );
}
