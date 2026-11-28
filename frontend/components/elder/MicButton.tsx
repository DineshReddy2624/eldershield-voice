import { Mic, Square } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";

export interface MicButtonProps {
  label: string;
  isListening: boolean;
  onPress: () => void;
  disabled?: boolean;
}

export function MicButton({
  label,
  isListening,
  onPress,
  disabled,
}: MicButtonProps) {
  return (
    <BigButton
      icon={
        isListening ? (
          <Square className="h-8 w-8" />
        ) : (
          <Mic className="h-8 w-8" />
        )
      }
      label={label}
      variant={isListening ? "warn" : "primary"}
      onClick={onPress}
      disabled={disabled}
    />
  );
}
